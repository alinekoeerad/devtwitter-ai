"""Canonical Pydantic v2 schemas for enriched Telegram posts."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class EnrichedPost(BaseModel):
    """Unified normalized representation of a Telegram channel message."""

    message_id: int
    year: int
    date_iso: str
    date_unixtime: int
    telegram_url: str
    reply_to_message_id: int | None = None
    child_reply_ids: list[int] = Field(default_factory=list)
    forwarded_from: str | None = None
    hashtags: list[str] = Field(default_factory=list)
    external_urls: list[str] = Field(default_factory=list)
    content_types: list[str] = Field(default_factory=list)
    reaction_score: int = 0

    # Extracted Text Layers
    clean_text: str = ""
    normalized_text: str = ""
    reply_context: str | None = None
    correction_notes: list[str] = Field(default_factory=list)
    media_extractions: list[dict[str, Any]] = Field(default_factory=list)
    web_extractions: list[dict[str, Any]] = Field(default_factory=list)
    poll_text: str | None = None

    # Tracking & Caching
    raw_hash: str
    is_dirty: bool = False
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
