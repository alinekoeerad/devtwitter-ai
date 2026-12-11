"""Telegram JSON message parser and bidirectional Reply Thread resolver."""

import hashlib
import json
import re
from typing import Any

from app.ingestion.schemas import EnrichedPost
from app.utils.persian import normalize_persian_bm25, normalize_persian_display

_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")
_HASHTAG_RE = re.compile(r"#([0-9A-Za-z_\u0600-\u06FF\u200c]+)")


def compute_raw_hash(raw_msg: dict[str, Any]) -> str:
    """Compute stable SHA-256 hash of a raw Telegram message dict."""
    canonical = json.dumps(raw_msg, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _render_text_entities(raw_text: Any) -> tuple[str, list[str], list[str]]:
    """Reconstruct Telegram mixed text array into Markdown, collecting URLs and hashtags."""
    if isinstance(raw_text, str):
        parts = [raw_text]
    elif isinstance(raw_text, list):
        parts = []
        for item in raw_text:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                etype = item.get("type", "")
                text = item.get("text", "")
                if etype == "pre":
                    lang = item.get("language", "") or ""
                    parts.append(f"\n```{lang}\n{text}\n```\n")
                elif etype == "code":
                    parts.append(f"`{text}`")
                elif etype == "text_link":
                    href = item.get("href", "")
                    parts.append(f"[{text}]({href})" if href else text)
                elif etype == "bold":
                    parts.append(f"**{text}**")
                elif etype == "italic":
                    parts.append(f"*{text}*")
                else:
                    parts.append(text)
    else:
        parts = []

    markdown = "".join(parts)
    urls: list[str] = []
    for match in _URL_RE.findall(markdown):
        cleaned = match.rstrip(".,;:!?")
        if "t.me/DevTwitter" in cleaned:
            continue
        if cleaned not in urls:
            urls.append(cleaned)

    hashtags: list[str] = []
    for tag in _HASHTAG_RE.findall(markdown):
        tag_norm = f"#{tag}"
        if tag_norm not in hashtags:
            hashtags.append(tag_norm)

    return markdown, urls, hashtags


def _format_poll(poll: dict[str, Any] | None) -> str | None:
    """Format a Telegram poll into readable Markdown."""
    if not poll:
        return None
    question = poll.get("question", "").strip()
    total = poll.get("total_voters", 0)
    answers = poll.get("answers", [])
    lines = [f"Poll: {question} (Total votes: {total})"]
    for ans in answers:
        lines.append(f"- {ans.get('text', '')}: {ans.get('voters', 0)} votes")
    return "\n".join(lines)


def _detect_content_types(raw_msg: dict[str, Any], external_urls: list[str], clean_text: str) -> list[str]:
    """Derive canonical content_types list for metadata filtering."""
    types: list[str] = []
    if clean_text:
        types.append("text")
    if external_urls:
        types.append("link")
    if raw_msg.get("photo"):
        types.append("photo")
    media_type = raw_msg.get("media_type") or ""
    mime_type = raw_msg.get("mime_type") or ""
    if media_type in {"voice_message", "audio_file"} or mime_type.startswith("audio/"):
        types.append("audio")
    if media_type in {"video_file", "animation"} or mime_type.startswith("video/"):
        types.append("video")
    if raw_msg.get("file") and mime_type == "application/pdf":
        types.append("pdf")
    elif raw_msg.get("file") and "audio" not in types and "video" not in types:
        types.append("file")
    if raw_msg.get("poll"):
        types.append("poll")
    return types or ["text"]


def parse_raw_message(raw_msg: dict[str, Any]) -> EnrichedPost | None:
    """Parse a raw Telegram JSON message into an EnrichedPost, or None if non-message."""
    if raw_msg.get("type") != "message":
        return None

    message_id = int(raw_msg["id"])
    date_iso = str(raw_msg.get("date", ""))
    year = int(date_iso[:4]) if len(date_iso) >= 4 and date_iso[:4].isdigit() else 0
    date_unixtime = int(raw_msg.get("date_unixtime") or 0)

    raw_markdown, external_urls, hashtags = _render_text_entities(raw_msg.get("text", ""))
    clean_text = normalize_persian_display(raw_markdown)
    normalized_text = normalize_persian_bm25(raw_markdown)

    reactions = raw_msg.get("reactions") or []
    reaction_score = sum(int(r.get("count", 0)) for r in reactions if isinstance(r, dict))

    poll_text = _format_poll(raw_msg.get("poll"))
    content_types = _detect_content_types(raw_msg, external_urls, clean_text)

    reply_to = raw_msg.get("reply_to_message_id")
    reply_to_id = int(reply_to) if reply_to is not None else None

    return EnrichedPost(
        message_id=message_id,
        year=year,
        date_iso=date_iso,
        date_unixtime=date_unixtime,
        telegram_url=f"https://t.me/DevTwitter/{message_id}",
        reply_to_message_id=reply_to_id,
        forwarded_from=raw_msg.get("forwarded_from"),
        hashtags=hashtags,
        external_urls=external_urls,
        content_types=content_types,
        reaction_score=reaction_score,
        clean_text=clean_text,
        normalized_text=normalized_text,
        poll_text=poll_text,
        raw_hash=compute_raw_hash(raw_msg),
    )


def resolve_reply_threads(
    posts: list[EnrichedPost],
    existing_by_id: dict[int, EnrichedPost],
) -> set[int]:
    """Resolve bidirectional Reply Threads and mark affected parents is_dirty=True.

    Returns the set of parent message_ids that were marked dirty and need re-indexing.
    """
    combined: dict[int, EnrichedPost] = {**existing_by_id}
    for post in posts:
        # Preserve existing parent-side thread links if post already existed
        if post.message_id in existing_by_id:
            prev = existing_by_id[post.message_id]
            post.child_reply_ids = list(prev.child_reply_ids)
            post.correction_notes = list(prev.correction_notes)
        combined[post.message_id] = post

    dirty_parent_ids: set[int] = set()
    for post in posts:
        parent_id = post.reply_to_message_id
        if parent_id is None or parent_id not in combined:
            continue

        parent = combined[parent_id]
        parent_snippet = (parent.clean_text or "").replace("\n", " ")[:180].strip()
        if parent_snippet:
            post.reply_context = f"[Reply to Post #{parent_id}: {parent_snippet}]"

        if post.message_id not in parent.child_reply_ids:
            parent.child_reply_ids.append(post.message_id)
            child_snippet = (post.clean_text or "").replace("\n", " ")[:180].strip()
            if child_snippet:
                parent.correction_notes.append(f"Post #{post.message_id}: {child_snippet}")
            parent.is_dirty = True
            dirty_parent_ids.add(parent_id)

    return dirty_parent_ids
