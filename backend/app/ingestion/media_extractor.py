"""Idempotent multimodal extractor with smart pre-filtering, Groq Whisper, ffmpeg, and Gemini Flash."""

import asyncio
import hashlib
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx
import pymupdf
from google import genai
from google.genai import types
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.db.sqlite import MediaCacheModel
from app.utils.retry import DailyCostTracker, retry_async
from app.utils.security import safe_async_get, safe_extract_archive_summary

_MIN_IMAGE_BYTES = 3072
_ARCHIVE_SUFFIXES = (".zip", ".tar.gz", ".tgz")
_TEXT_SUFFIXES = (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ts", ".js", ".sh")


def media_sha256(media_path: str, media_type: str) -> str:
    """Compute stable cache key for a Telegram media attachment."""
    return hashlib.sha256(f"{media_path}:{media_type}".encode("utf-8")).hexdigest()


def should_extract_media(
    raw_msg: dict[str, Any],
    clean_text: str,
    external_urls: list[str],
    settings: Settings,
) -> tuple[bool, str]:
    """Smart pre-filtering to skip low-value GIFs/stickers and long-caption news banners."""
    media_type = str(raw_msg.get("media_type") or "")
    if media_type == "sticker":
        return False, "skipped_sticker"
    if media_type == "animation" and settings.skip_animations:
        return False, "skipped_animation"

    mime_type = str(raw_msg.get("mime_type") or "")
    is_image = bool(raw_msg.get("photo")) or mime_type.startswith("image/")
    if (
        is_image
        and settings.skip_banner_images_with_links
        and bool(external_urls)
        and len(clean_text or "") > settings.image_ocr_max_caption_chars
    ):
        return False, "skipped_banner_with_link"

    return True, "actionable"


class MediaExtractor:
    """Extracts and caches semantic context from Telegram media attachments."""

    def __init__(
        self,
        settings: Settings,
        session_maker: async_sessionmaker[AsyncSession],
        genai_client: genai.Client | None,
        cost_tracker: DailyCostTracker,
    ) -> None:
        self.settings = settings
        self.session_maker = session_maker
        self.genai_client = genai_client
        self.cost_tracker = cost_tracker
        self.max_media_bytes = settings.max_media_size_mb * 1024 * 1024
        self._inflight_locks: dict[str, asyncio.Lock] = {}

    async def extract_message_media(
        self,
        raw_msg: dict[str, Any],
        media_domain: str,
        tiers: set[str],
        clean_text: str = "",
        external_urls: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Extract all applicable media attachments for a message according to active tiers & filters."""
        results: list[dict[str, Any]] = []
        urls = external_urls or []

        media_type = str(raw_msg.get("media_type") or "")
        if media_type == "sticker":
            emoji = raw_msg.get("sticker_emoji") or ""
            if emoji:
                results.append(
                    {
                        "type": "sticker",
                        "filename": str(raw_msg.get("file_name") or "sticker"),
                        "ocr_or_transcript": "",
                        "summary": f"Sticker: {emoji}",
                        "status": "ok",
                    }
                )
            return results

        allowed, reason = should_extract_media(raw_msg, clean_text, urls, self.settings)
        if not allowed:
            return [{"type": media_type or "photo", "filename": "", "ocr_or_transcript": "", "summary": "", "status": reason}]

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
            mime_type = str(raw_msg.get("mime_type") or "")
            filename = str(raw_msg.get("file_name") or Path(str(file_path)).name)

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
        lock = self._inflight_locks.setdefault(key, asyncio.Lock())
        async with lock:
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
                elif media_type == "audio":
                    ocr_or_transcript, summary = await self._process_audio(data, mime_type, filename)
                elif media_type == "video":
                    ocr_or_transcript, summary = await self._process_video(data, mime_type, filename)
                else:
                    ocr_or_transcript, summary = await self._process_document(data, mime_type, filename)
            except Exception as exc:  # noqa: BLE001
                status = "failed"
                error_reason = f"{type(exc).__name__}: {str(exc)[:240]}"

            now = datetime.now(timezone.utc)
            ocr_val = ocr_or_transcript[:20000]
            summary_val = summary[:8000]

            async with self.session_maker() as session:
                stmt = (
                    sqlite_insert(MediaCacheModel)
                    .values(
                        media_hash=key,
                        media_path=relative_path,
                        media_type=media_type,
                        ocr_or_transcript=ocr_val,
                        summary=summary_val,
                        status=status,
                        error_reason=error_reason,
                        updated_at=now,
                    )
                    .on_conflict_do_update(
                        index_elements=["media_hash"],
                        set_={
                            "ocr_or_transcript": ocr_val,
                            "summary": summary_val,
                            "status": status,
                            "error_reason": error_reason,
                            "updated_at": now,
                        },
                    )
                )
                await session.execute(stmt)
                await session.commit()

            return {
                "type": media_type,
                "filename": filename,
                "ocr_or_transcript": ocr_val,
                "summary": summary_val,
                "status": status,
            }

    async def _process_image(self, data: bytes, mime_type: str) -> tuple[str, str]:
        if len(data) < _MIN_IMAGE_BYTES:
            return "", ""
        if self.genai_client is None:
            raise RuntimeError("GEMINI_API_KEY is required for online Vision OCR (or use offline MediaCache).")

        self.cost_tracker.record(0.0003)
        prompt = (
            "Analyze this technical image from a software engineering channel. "
            "1) Extract any exact OCR text, code snippets, terminal commands, or error messages verbatim. "
            "2) Provide a concise technical summary in Persian explaining diagrams, UI, or tools shown."
        )
        resp = await retry_async(
            lambda: self.genai_client.aio.models.generate_content(  # type: ignore[union-attr]
                model=self.settings.fast_llm_model,
                contents=[
                    types.Part.from_bytes(data=data, mime_type=mime_type or "image/jpeg"),
                    prompt,
                ],
            )
        )
        return (resp.text or "").strip(), ""

    async def _transcribe_groq_whisper(self, data: bytes, filename: str, mime_type: str) -> str:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await retry_async(
                lambda: client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
                    data={"model": self.settings.groq_whisper_model},
                    files={"file": (filename, data, mime_type or "audio/ogg")},
                )
            )
            resp.raise_for_status()
            return (resp.json().get("text") or "").strip()

    async def _process_audio(self, data: bytes, mime_type: str, filename: str) -> tuple[str, str]:
        if self.settings.groq_api_key:
            transcript = await self._transcribe_groq_whisper(data, filename, mime_type)
            return transcript, ""
        return await self._process_av_via_files_api(data, "audio", mime_type, filename)

    async def _process_video(self, data: bytes, mime_type: str, filename: str) -> tuple[str, str]:
        if self.settings.video_extract_mode == "raw_upload":
            return await self._process_av_via_files_api(data, "video", mime_type, filename)

        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg not found on PATH for audio_keyframes video extraction.")

        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / (Path(filename).name or "video.mp4")
            audio_path = Path(tmpdir) / "audio.mp3"
            video_path.write_bytes(data)

            # Extract audio track
            await asyncio.to_thread(
                subprocess.run,
                ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-acodec", "libmp3lame", "-q:a", "4", str(audio_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

            # Sample up to 3 keyframes
            await asyncio.to_thread(
                subprocess.run,
                ["ffmpeg", "-y", "-i", str(video_path), "-vf", "fps=1/10", "-vframes", "3", str(Path(tmpdir) / "frame_%02d.jpg")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

            parts: list[str] = []
            if audio_path.exists() and audio_path.stat().st_size > 1024:
                audio_text, _ = await self._process_audio(audio_path.read_bytes(), "audio/mpeg", "audio.mp3")
                if audio_text:
                    parts.append(f"Audio Transcript:\n{audio_text}")

            for frame_file in sorted(Path(tmpdir).glob("frame_*.jpg"))[:3]:
                if self.genai_client is not None:
                    frame_text, _ = await self._process_image(frame_file.read_bytes(), "image/jpeg")
                    if frame_text:
                        parts.append(f"Keyframe ({frame_file.name}):\n{frame_text}")

            return "\n\n".join(parts).strip(), ""

    async def _process_av_via_files_api(
        self, data: bytes, media_type: str, mime_type: str, filename: str
    ) -> tuple[str, str]:
        if self.genai_client is None:
            raise RuntimeError("GEMINI_API_KEY is required for Gemini Files API extraction.")
        self.cost_tracker.record(0.001 if media_type == "audio" else 0.004)
        suffix = Path(filename).suffix or (".ogg" if media_type == "audio" else ".mp4")
        tmp_path = ""
        uploaded = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(data)
                tmp_path = tmp.name

            uploaded = await retry_async(
                lambda: self.genai_client.aio.files.upload(  # type: ignore[union-attr]
                    file=tmp_path,
                    config=types.UploadFileConfig(mime_type=mime_type),
                )
            )
            prompt = (
                "Transcribe spoken Persian/English audio verbatim and summarize key technical "
                "points, tools, or visual demonstrations shown in Persian."
            )
            resp = await retry_async(
                lambda: self.genai_client.aio.models.generate_content(  # type: ignore[union-attr]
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
                doc = pymupdf.open(stream=data, filetype="pdf")
                pages_text = [page.get_text("text") for page in doc]
                full_text = "\n\n".join(pages_text).strip()
                avg_chars = len(full_text) / max(len(doc), 1)
                first_page_png = doc[0].get_pixmap(dpi=150).tobytes("png") if len(doc) > 0 and avg_chars < 50 else None
                return full_text, len(doc), first_page_png

            pdf_text, _page_count, fallback_png = await asyncio.to_thread(_extract_pdf)
            if fallback_png is not None and self.genai_client is not None:
                ocr_text, _ = await self._process_image(fallback_png, "image/png")
                return f"{pdf_text}\n\n{ocr_text}".strip(), ""
            return pdf_text[:20000], ""

        if mime_type.startswith("text/") or lower.endswith(_TEXT_SUFFIXES):
            return data.decode("utf-8", errors="replace")[:20000], ""

        return f"Attached file: {filename} ({mime_type})", ""
