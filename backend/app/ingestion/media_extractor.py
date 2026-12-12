"""Idempotent multimodal extractor for Images, Audio, Video, PDFs, Text/Code, and Archives."""

import asyncio
import hashlib
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import fitz  # PyMuPDF
import httpx
from google import genai
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.db.sqlite import MediaCacheModel
from app.utils.retry import DailyCostTracker, retry_async
from app.utils.security import safe_async_get, safe_extract_archive_summary

_MIN_IMAGE_BYTES = 3072
_ARCHIVE_SUFFIXES = (".zip", ".tar.gz", ".tgz")
_TEXT_SUFFIXES = (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".js", ".ts", ".sh")


def media_sha256(media_path: str, media_type: str) -> str:
    """Compute stable cache key for a Telegram media attachment."""
    return hashlib.sha256(f"{media_path}:{media_type}".encode("utf-8")).hexdigest()


class MediaExtractor:
    """Extracts and caches semantic context from Telegram media attachments."""

    def __init__(
        self,
        settings: Settings,
        session_maker: async_sessionmaker[AsyncSession],
        genai_client: genai.Client,
        cost_tracker: DailyCostTracker,
    ) -> None:
        self.settings = settings
        self.session_maker = session_maker
        self.genai_client = genai_client
        self.cost_tracker = cost_tracker
        self.max_media_bytes = settings.max_media_size_mb * 1024 * 1024

    async def extract_message_media(
        self,
        raw_msg: dict[str, Any],
        media_domain: str,
        tiers: set[str],
    ) -> list[dict[str, Any]]:
        """Extract all applicable media attachments for a message according to active tiers."""
        results: list[dict[str, Any]] = []

        photo_path = raw_msg.get("photo")
        if photo_path and "image" in tiers:
            results.append(
                await self._extract_cached(
                    media_domain=media_domain,
                    relative_path=str(photo_path),
                    media_type="photo",
                    mime_type="image/jpeg",
                    filename=Path(str(photo_path)).name,
                )
            )

        file_path = raw_msg.get("file")
        if file_path:
            media_type = str(raw_msg.get("media_type") or "")
            mime_type = str(raw_msg.get("mime_type") or "")
            filename = str(raw_msg.get("file_name") or Path(str(file_path)).name)

            if media_type == "sticker":
                emoji = raw_msg.get("sticker_emoji") or ""
                if emoji:
                    results.append(
                        {
                            "type": "sticker",
                            "filename": filename,
                            "ocr_or_transcript": "",
                            "summary": f"Sticker: {emoji}",
                            "status": "ok",
                        }
                    )
                return results

            is_audio = media_type in {"voice_message", "audio_file"} or mime_type.startswith("audio/")
            is_video = media_type in {"video_file", "animation"} or mime_type.startswith("video/")
            is_image = mime_type.startswith("image/")

            if is_image and "image" in tiers:
                results.append(
                    await self._extract_cached(media_domain, str(file_path), "image", mime_type, filename)
                )
            elif is_audio and "audio" in tiers:
                results.append(
                    await self._extract_cached(media_domain, str(file_path), "audio", mime_type or "audio/ogg", filename)
                )
            elif is_video and "video" in tiers:
                results.append(
                    await self._extract_cached(media_domain, str(file_path), "video", mime_type or "video/mp4", filename)
                )
            elif not is_audio and not is_video and not is_image and ("image" in tiers or "file" in tiers):
                results.append(
                    await self._extract_cached(media_domain, str(file_path), "document", mime_type, filename)
                )

        return results

    async def _extract_cached(
        self,
        media_domain: str,
        relative_path: str,
        media_type: str,
        mime_type: str,
        filename: str,
    ) -> dict[str, Any]:
        key = media_sha256(relative_path, media_type)
        async with self.session_maker() as session:
            cached = await session.get(MediaCacheModel, key)
            if cached is not None:
                return {
                    "type": cached.media_type,
                    "filename": filename,
                    "ocr_or_transcript": cached.ocr_or_transcript,
                    "summary": cached.summary,
                    "status": cached.status,
                }

        full_url = urljoin(media_domain, relative_path.lstrip("/"))
        ocr_or_transcript = ""
        summary = ""
        status = "ok"
        error_reason: str | None = None

        try:
            async with httpx.AsyncClient() as client:
                resp = await retry_async(
                    lambda: safe_async_get(
                        client,
                        full_url,
                        timeout=30.0,
                        max_bytes=self.max_media_bytes,
                    )
                )
                resp.raise_for_status()
                data = resp.content

            if media_type in {"photo", "image"}:
                ocr_or_transcript, summary = await self._process_image(data, mime_type)
            elif media_type in {"audio", "video"}:
                ocr_or_transcript, summary = await self._process_av_via_files_api(
                    data, media_type, mime_type, filename
                )
            else:
                ocr_or_transcript, summary = await self._process_document(data, mime_type, filename)
        except Exception as exc:  # noqa: BLE001
            status = "failed"
            error_reason = f"{type(exc).__name__}: {str(exc)[:240]}"

        async with self.session_maker() as session:
            row = await session.get(MediaCacheModel, key)
            if row is None:
                row = MediaCacheModel(
                    media_hash=key,
                    media_path=relative_path,
                    media_type=media_type,
                )
                session.add(row)
            row.ocr_or_transcript = ocr_or_transcript[:20000]
            row.summary = summary[:8000]
            row.status = status
            row.error_reason = error_reason
            row.updated_at = datetime.now(timezone.utc)
            await session.commit()

        return {
            "type": media_type,
            "filename": filename,
            "ocr_or_transcript": ocr_or_transcript[:20000],
            "summary": summary[:8000],
            "status": status,
        }

    async def _process_image(self, data: bytes, mime_type: str) -> tuple[str, str]:
        if len(data) < _MIN_IMAGE_BYTES:
            return "", ""

        self.cost_tracker.record(0.0003)
        prompt = (
            "Analyze this technical image from a software engineering channel. "
            "1) Extract any exact OCR text, code snippets, terminal commands, or error messages verbatim. "
            "2) Provide a concise technical summary in Persian explaining diagrams, UI, or tools shown."
        )
        resp = await retry_async(
            lambda: self.genai_client.aio.models.generate_content(
                model=self.settings.fast_llm_model,
                contents=[
                    types.Part.from_bytes(data=data, mime_type=mime_type or "image/jpeg"),
                    prompt,
                ],
            )
        )
        text = (resp.text or "").strip()
        return text, ""

    async def _process_av_via_files_api(
        self, data: bytes, media_type: str, mime_type: str, filename: str
    ) -> tuple[str, str]:
        self.cost_tracker.record(0.001 if media_type == "audio" else 0.004)
        suffix = Path(filename).suffix or (".ogg" if media_type == "audio" else ".mp4")
        tmp_path = ""
        uploaded = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(data)
                tmp_path = tmp.name

            uploaded = await retry_async(
                lambda: self.genai_client.aio.files.upload(
                    file=tmp_path,
                    config=types.UploadFileConfig(mime_type=mime_type),
                )
            )
            prompt = (
                "Transcribe spoken Persian/English audio verbatim and summarize key technical "
                "points, tools, or visual demonstrations shown in Persian."
            )
            resp = await retry_async(
                lambda: self.genai_client.aio.models.generate_content(
                    model=self.settings.fast_llm_model,
                    contents=[uploaded, prompt],
                )
            )
            return (resp.text or "").strip(), ""
        finally:
            if uploaded is not None and getattr(uploaded, "name", None):
                try:
                    await self.genai_client.aio.files.delete(name=uploaded.name)
                except Exception:  # noqa: BLE001
                    pass
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    async def _process_document(self, data: bytes, mime_type: str, filename: str) -> tuple[str, str]:
        lower = filename.lower()
        if lower.endswith(_ARCHIVE_SUFFIXES):
            summary = await asyncio.to_thread(safe_extract_archive_summary, data, filename)
            return summary, ""

        if mime_type == "application/pdf" or lower.endswith(".pdf"):
            def _extract_pdf() -> tuple[str, int, bytes | None]:
                doc = fitz.open(stream=data, filetype="pdf")
                pages_text = [page.get_text("text") for page in doc]
                full_text = "\n\n".join(pages_text).strip()
                avg_chars = len(full_text) / max(len(doc), 1)
                first_page_png = doc[0].get_pixmap(dpi=150).tobytes("png") if len(doc) > 0 and avg_chars < 50 else None
                return full_text, len(doc), first_page_png

            pdf_text, _page_count, fallback_png = await asyncio.to_thread(_extract_pdf)
            if fallback_png is not None:
                ocr_text, _ = await self._process_image(fallback_png, "image/png")
                return f"{pdf_text}\n\n{ocr_text}".strip(), ""
            return pdf_text[:20000], ""

        if mime_type.startswith("text/") or lower.endswith(_TEXT_SUFFIXES):
            return data.decode("utf-8", errors="replace")[:20000], ""

        return f"Attached file: {filename} ({mime_type})", ""
