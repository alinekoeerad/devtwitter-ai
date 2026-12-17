"""Idempotent async web, GitHub repo, and YouTube context extractor with SSRF protection."""

import asyncio
import hashlib
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
import trafilatura
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from youtube_transcript_api import YouTubeTranscriptApi

from app.config import Settings
from app.db.sqlite import UrlCacheModel
from app.utils.retry import retry_async
from app.utils.security import UnsafeURLError, safe_async_get

_GITHUB_REPO_RE = re.compile(r"^/([^/]+)/([^/]+?)(?:\.git)?/?$")
_YOUTUBE_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def url_sha256(url: str) -> str:
    """Compute SHA-256 hash of a normalized URL."""
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


class WebExtractor:
    """Extracts and caches GitHub repos, YouTube transcripts, and general web articles."""

    def __init__(
        self,
        settings: Settings,
        session_maker: async_sessionmaker[AsyncSession],
    ) -> None:
        self.settings = settings
        self.session_maker = session_maker
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)
        self._inflight_locks: dict[str, asyncio.Lock] = {}

    async def extract_urls(self, urls: list[str]) -> list[dict[str, Any]]:
        """Extract all URLs concurrently with semaphore & SQLite UrlCache."""
        if not urls:
            return []
        tasks = [self._extract_single_guarded(u) for u in urls]
        return await asyncio.gather(*tasks)

    async def _extract_single_guarded(self, url: str) -> dict[str, Any]:
        async with self._semaphore:
            return await self.extract_single(url)

    async def extract_single(self, url: str) -> dict[str, Any]:
        """Check UrlCache first, otherwise fetch & persist result."""
        h = url_sha256(url)
        lock = self._inflight_locks.setdefault(h, asyncio.Lock())
        async with lock:
            async with self.session_maker() as session:
                cached = await session.get(UrlCacheModel, h)
                if cached is not None:
                    return {
                        "url": cached.url,
                        "title": cached.title,
                        "extracted_markdown": cached.extracted_markdown,
                        "status": cached.status,
                    }

            title = ""
            markdown = ""
            status = "ok"
            error_reason: str | None = None

            try:
                parsed = urlparse(url)
                host = (parsed.hostname or "").lower()
                if host in {"github.com", "www.github.com"} and _GITHUB_REPO_RE.match(parsed.path):
                    title, markdown = await self._fetch_github_repo(parsed.path)
                elif _YOUTUBE_ID_RE.search(url):
                    video_id = _YOUTUBE_ID_RE.search(url).group(1)  # type: ignore[union-attr]
                    title, markdown = await self._fetch_youtube(url, video_id)
                else:
                    title, markdown = await self._fetch_web_article(url)
            except UnsafeURLError as exc:
                status = "failed"
                error_reason = f"SSRF blocked: {exc}"
            except Exception as exc:  # noqa: BLE001
                status = "failed"
                error_reason = f"{type(exc).__name__}: {str(exc)[:240]}"

            now = datetime.now(timezone.utc)
            title_val = title[:500]
            markdown_val = markdown[:20000]

            async with self.session_maker() as session:
                stmt = (
                    sqlite_insert(UrlCacheModel)
                    .values(
                        url_hash=h,
                        url=url,
                        title=title_val,
                        extracted_markdown=markdown_val,
                        status=status,
                        error_reason=error_reason,
                        updated_at=now,
                    )
                    .on_conflict_do_update(
                        index_elements=["url_hash"],
                        set_={
                            "title": title_val,
                            "extracted_markdown": markdown_val,
                            "status": status,
                            "error_reason": error_reason,
                            "updated_at": now,
                        },
                    )
                )
                await session.execute(stmt)
                await session.commit()

            return {
                "url": url,
                "title": title_val,
                "extracted_markdown": markdown_val,
                "status": status,
            }

    async def _fetch_github_repo(self, path: str) -> tuple[str, str]:
        match = _GITHUB_REPO_RE.match(path)
        assert match is not None
        owner, repo = match.group(1), match.group(2)
        headers = {"Accept": "application/vnd.github.v3+json", "User-Agent": _USER_AGENT}
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"

        async with httpx.AsyncClient() as client:
            meta_resp = await retry_async(
                lambda: safe_async_get(
                    client,
                    f"https://api.github.com/repos/{owner}/{repo}",
                    timeout=self.settings.web_fetch_timeout_seconds,
                    headers=headers,
                )
            )
            meta_resp.raise_for_status()
            meta = meta_resp.json()
            title = meta.get("full_name") or f"{owner}/{repo}"
            desc = meta.get("description") or ""
            topics = ", ".join(meta.get("topics") or [])
            stars = meta.get("stargazers_count", 0)

            readme_text = ""
            readme_headers = {**headers, "Accept": "application/vnd.github.raw+json"}
            try:
                readme_resp = await safe_async_get(
                    client,
                    f"https://api.github.com/repos/{owner}/{repo}/readme",
                    timeout=self.settings.web_fetch_timeout_seconds,
                    headers=readme_headers,
                )
                if readme_resp.status_code == 200:
                    readme_text = readme_resp.text[:16000]
            except Exception:  # noqa: BLE001
                readme_text = ""

        parts = [f"# {title} (Stars: {stars})"]
        if desc:
            parts.append(desc)
        if topics:
            parts.append(f"Topics: {topics}")
        if readme_text:
            parts.append(readme_text)
        return title, "\n\n".join(parts)

    async def _fetch_youtube(self, url: str, video_id: str) -> tuple[str, str]:
        title = f"YouTube Video ({video_id})"
        try:
            async with httpx.AsyncClient() as client:
                oembed = await safe_async_get(
                    client,
                    f"https://www.youtube.com/oembed?url={url}&format=json",
                    timeout=self.settings.web_fetch_timeout_seconds,
                    headers={"User-Agent": _USER_AGENT},
                )
                if oembed.status_code == 200:
                    title = oembed.json().get("title") or title
        except Exception:  # noqa: BLE001
            pass

        transcript_text = ""
        try:
            def _get_transcript() -> str:
                api = YouTubeTranscriptApi()
                fetched = api.fetch(video_id, languages=["fa", "en"])
                return " ".join(snippet.text for snippet in fetched)

            transcript_text = await asyncio.to_thread(_get_transcript)
        except Exception:  # noqa: BLE001
            transcript_text = ""

        if not transcript_text:
            return title, f"Video: {title} ({url})"
        return title, f"# {title}\n\n{transcript_text[:18000]}"

    async def _fetch_web_article(self, url: str) -> tuple[str, str]:
        headers = {"User-Agent": _USER_AGENT, "Accept-Language": "fa,en;q=0.9"}
        async with httpx.AsyncClient() as client:
            resp = await retry_async(
                lambda: safe_async_get(
                    client,
                    url,
                    timeout=self.settings.web_fetch_timeout_seconds,
                    headers=headers,
                    max_bytes=2 * 1024 * 1024,
                )
            )
            resp.raise_for_status()
            html = resp.text

        extracted = await asyncio.to_thread(
            trafilatura.extract,
            html,
            output_format="markdown",
            include_links=False,
        )
        meta = await asyncio.to_thread(trafilatura.extract_metadata, html)
        title = (meta.title if meta and meta.title else "") or urlparse(url).netloc
        markdown = (extracted or "").strip()
        if not markdown:
            raise ValueError("Empty content extracted by trafilatura")
        return title, markdown[:20000]
