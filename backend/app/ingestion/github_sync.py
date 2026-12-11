"""Async GitHub repository sync client and dry-run media inventory builder."""

from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class YearFileMeta:
    """Metadata for a yearly JSON export in DevTwitter/devtwitter-data."""

    year: int
    name: str
    sha: str
    download_url: str


@dataclass
class DryRunInventory:
    """Media & cost summary produced by --dry-run."""

    years: list[int] = field(default_factory=list)
    total_messages: int = 0
    text_only_count: int = 0
    photo_count: int = 0
    audio_count: int = 0
    video_count: int = 0
    pdf_count: int = 0
    other_file_count: int = 0
    external_url_count: int = 0
    poll_count: int = 0
    estimated_audio_video_mb: float = 0.0
    estimated_embedding_cost_usd: float = 0.0
    estimated_multimodal_cost_usd: float = 0.0


class GitHubSyncClient:
    """Fetches yearly JSON exports dynamically from GitHub."""

    def __init__(self, repo: str, github_token: str = "") -> None:
        self.repo = repo
        self.headers = {"Accept": "application/vnd.github.v3+json"}
        if github_token:
            self.headers["Authorization"] = f"Bearer {github_token}"

    async def discover_yearly_files(self) -> list[YearFileMeta]:
        """Discover {YEAR}.json files dynamically from the GitHub Contents API."""
        url = f"https://api.github.com/repos/{self.repo}/contents/"
        async with httpx.AsyncClient(timeout=30.0, headers=self.headers) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            items = resp.json()

        yearly: list[YearFileMeta] = []
        for item in items:
            name = item.get("name", "")
            if item.get("type") == "file" and name.endswith(".json") and name[:-5].isdigit():
                yearly.append(
                    YearFileMeta(
                        year=int(name[:-5]),
                        name=name,
                        sha=item.get("sha", ""),
                        download_url=item.get("download_url", ""),
                    )
                )
        return sorted(yearly, key=lambda x: x.year)

    async def fetch_year_json(self, download_url: str) -> dict[str, Any]:
        """Download and parse a yearly Telegram export JSON file."""
        async with httpx.AsyncClient(timeout=60.0, headers=self.headers) as client:
            resp = await client.get(download_url)
            resp.raise_for_status()
            return resp.json()


def build_dry_run_inventory(year_payloads: list[tuple[int, dict[str, Any]]]) -> DryRunInventory:
    """Compute counts, approximate media volume, and estimated API cost without mutating DBs."""
    inv = DryRunInventory()
    for year, payload in year_payloads:
        inv.years.append(year)
        for msg in payload.get("messages", []):
            if msg.get("type") != "message":
                continue
            inv.total_messages += 1
            media_type = msg.get("media_type") or ""
            mime_type = msg.get("mime_type") or ""
            has_media = False

            if msg.get("photo"):
                inv.photo_count += 1
                has_media = True
            if media_type in {"voice_message", "audio_file"} or mime_type.startswith("audio/"):
                inv.audio_count += 1
                inv.estimated_audio_video_mb += 1.5
                has_media = True
            if media_type in {"video_file", "animation"} or mime_type.startswith("video/"):
                inv.video_count += 1
                inv.estimated_audio_video_mb += 8.0
                has_media = True
            if msg.get("file") and mime_type == "application/pdf":
                inv.pdf_count += 1
                has_media = True
            elif msg.get("file") and not has_media:
                inv.other_file_count += 1
                has_media = True

            if msg.get("poll"):
                inv.poll_count += 1

            raw_text = msg.get("text", "")
            text_str = str(raw_text)
            if "http://" in text_str or "https://" in text_str:
                inv.external_url_count += 1

            if not has_media:
                inv.text_only_count += 1

    # Rough conservative API cost estimates (Gemini Flash + Embeddings)
    inv.estimated_embedding_cost_usd = round(inv.total_messages * 0.00005, 4)
    inv.estimated_multimodal_cost_usd = round(
        (inv.photo_count * 0.0003)
        + (inv.audio_count * 0.001)
        + (inv.video_count * 0.004)
        + (inv.pdf_count * 0.001),
        4,
    )
    return inv
