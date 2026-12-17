"""Async GitHub repository sync client and dry-run media inventory builder."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings
from app.ingestion.text_parser import parse_raw_message


@dataclass
class YearFileMeta:
    """Metadata for a yearly JSON export in DevTwitter/devtwitter-data."""

    year: int
    name: str
    sha: str
    download_url: str


@dataclass
class DryRunInventory:
    """Media & cost summary produced by --dry-run (including filtered vs actionable counts)."""

    years: list[int] = field(default_factory=list)
    total_messages: int = 0
    text_only_count: int = 0
    photo_count: int = 0
    actionable_photo_count: int = 0
    skipped_banner_photo_count: int = 0
    audio_count: int = 0
    video_count: int = 0
    actionable_video_count: int = 0
    skipped_animation_count: int = 0
    skipped_sticker_count: int = 0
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
        """Discover {YEAR}.json files dynamically from GitHub API with raw.githubusercontent fallback."""
        url = f"https://api.github.com/repos/{self.repo}/contents/"
        async with httpx.AsyncClient(timeout=30.0, headers=self.headers) as client:
            try:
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
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in {403, 429}:
                    raise
                print(
                    f"[GitHubSync] Contents API returned {exc.response.status_code}; "
                    "falling back to raw.githubusercontent.com probe...",
                    flush=True,
                )
                yearly = []
                max_year = datetime.now(timezone.utc).year + 1
                for yr in range(2020, max_year + 1):
                    raw_url = f"https://raw.githubusercontent.com/{self.repo}/refs/heads/main/{yr}.json"
                    head_resp = await client.head(raw_url, follow_redirects=True)
                    if head_resp.status_code == 200:
                        yearly.append(
                            YearFileMeta(
                                year=yr,
                                name=f"{yr}.json",
                                sha=head_resp.headers.get("etag", "").strip('"'),
                                download_url=raw_url,
                            )
                        )
                return yearly

    async def fetch_year_json(self, download_url: str) -> dict[str, Any]:
        """Download and parse a yearly Telegram export JSON file."""
        async with httpx.AsyncClient(timeout=60.0, headers=self.headers) as client:
            resp = await client.get(download_url)
            resp.raise_for_status()
            return resp.json()


def build_dry_run_inventory(
    year_payloads: list[tuple[int, dict[str, Any]]],
    settings: Settings | None = None,
) -> DryRunInventory:
    """Compute counts, filtered vs actionable media items, volume, and API cost without mutating DBs."""
    cfg = settings or Settings()
    inv = DryRunInventory()

    for year, payload in year_payloads:
        inv.years.append(year)
        for msg in payload.get("messages", []):
            post = parse_raw_message(msg)
            if post is None:
                continue

            inv.total_messages += 1
            media_type = str(msg.get("media_type") or "")
            mime_type = str(msg.get("mime_type") or "")
            has_media = False

            if msg.get("photo"):
                inv.photo_count += 1
                has_media = True
                if (
                    cfg.skip_banner_images_with_links
                    and post.external_urls
                    and len(post.clean_text) > cfg.image_ocr_max_caption_chars
                ):
                    inv.skipped_banner_photo_count += 1
                else:
                    inv.actionable_photo_count += 1

            if media_type == "sticker":
                inv.skipped_sticker_count += 1
                has_media = True
            elif media_type == "animation":
                inv.video_count += 1
                has_media = True
                if cfg.skip_animations:
                    inv.skipped_animation_count += 1
                else:
                    inv.actionable_video_count += 1
                    inv.estimated_audio_video_mb += 3.0
            elif media_type in {"voice_message", "audio_file"} or mime_type.startswith("audio/"):
                inv.audio_count += 1
                inv.estimated_audio_video_mb += 1.5
                has_media = True
            elif media_type == "video_file" or mime_type.startswith("video/"):
                inv.video_count += 1
                inv.actionable_video_count += 1
                inv.estimated_audio_video_mb += 8.0
                has_media = True
            elif msg.get("file") and mime_type == "application/pdf":
                inv.pdf_count += 1
                has_media = True
            elif msg.get("file") and not has_media:
                inv.other_file_count += 1
                has_media = True

            if msg.get("poll"):
                inv.poll_count += 1
            if post.external_urls:
                inv.external_url_count += 1
            if not has_media:
                inv.text_only_count += 1

    # Local fastembed embeddings cost $0.00
    inv.estimated_embedding_cost_usd = 0.0
    inv.estimated_multimodal_cost_usd = round(
        (inv.actionable_photo_count * 0.0003)
        + (inv.audio_count * 0.001)
        + (inv.actionable_video_count * 0.002)
        + (inv.pdf_count * 0.001),
        4,
    )
    return inv
