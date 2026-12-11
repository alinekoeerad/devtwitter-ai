"""Post-to-Chunk Hierarchy builder with deterministic uuid5 IDs and BM25 header exclusion."""

import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.ingestion.schemas import EnrichedPost
from app.utils.persian import normalize_persian_bm25

DEVTWITTER_UUID_NAMESPACE = uuid.UUID("7f3b9a2e-6d41-4c8f-9b0a-1e5d2c8a4f60")

PRIMARY_MAX_CHARS = 4500
SECONDARY_CHUNK_CHARS = 3600
SECONDARY_OVERLAP_CHARS = 500


class ChunkRecord(BaseModel):
    """A single indexable chunk derived from an EnrichedPost."""

    point_id: str
    message_id: int
    chunk_idx: int
    chunk_type: str  # "primary" | "web" | "document"
    dense_text: str  # Includes contextual header for Dense embeddings & LLM prompt
    bm25_text: str   # Excludes contextual header; ZWNJ converted to space
    payload: dict[str, Any] = Field(default_factory=dict)


def make_point_id(message_id: int, chunk_idx: int) -> str:
    """Return deterministic UUIDv5 string for (message_id, chunk_idx)."""
    return str(uuid.uuid5(DEVTWITTER_UUID_NAMESPACE, f"{message_id}:{chunk_idx}"))


def build_contextual_header(post: EnrichedPost) -> str:
    """Build compact metadata header for Dense embeddings and LLM prompt only."""
    date_part = post.date_iso.split("T")[0] if post.date_iso else str(post.year)
    tags_part = " ".join(post.hashtags[:8]) if post.hashtags else "none"
    sources_part = ", ".join(post.content_types) if post.content_types else "text"
    return f"[Post #{post.message_id} | Date: {date_part} | Tags: {tags_part} | Sources: {sources_part}]"


def _split_recursive(text: str, max_chars: int = SECONDARY_CHUNK_CHARS, overlap: int = SECONDARY_OVERLAP_CHARS) -> list[str]:
    """Split long markdown/text by paragraphs with overlap."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
                tail = current[-overlap:] if overlap > 0 and len(current) > overlap else ""
                current = f"{tail}\n\n{para}".strip() if tail else para
            else:
                # Single oversized paragraph: hard-slice cleanly
                start = 0
                while start < len(para):
                    end = min(start + max_chars, len(para))
                    chunks.append(para[start:end])
                    if end >= len(para):
                        break
                    start = max(0, end - overlap)
                current = ""
    if current:
        chunks.append(current)
    return chunks


def build_post_chunks(post: EnrichedPost) -> list[ChunkRecord]:
    """Convert an EnrichedPost into primary and secondary ChunkRecords."""
    header = build_contextual_header(post)
    base_payload: dict[str, Any] = {
        "message_id": post.message_id,
        "year": post.year,
        "date_iso": post.date_iso,
        "date_unixtime": post.date_unixtime,
        "telegram_url": post.telegram_url,
        "content_types": post.content_types,
        "hashtags": post.hashtags,
        "external_urls": post.external_urls,
        "reaction_score": post.reaction_score,
        "reply_to_message_id": post.reply_to_message_id,
        "child_reply_ids": post.child_reply_ids,
    }

    primary_parts: list[str] = []
    if post.reply_context:
        primary_parts.append(post.reply_context)
    if post.clean_text:
        primary_parts.append(post.clean_text)
    if post.poll_text:
        primary_parts.append(post.poll_text)
    for media in post.media_extractions:
        summary = media.get("summary") or ""
        ocr = media.get("ocr_or_transcript") or ""
        combined_media = "\n".join(p for p in (summary, ocr) if p).strip()
        if combined_media:
            primary_parts.append(combined_media)
    if post.correction_notes:
        notes_block = "\n".join(f"- {note}" for note in post.correction_notes)
        primary_parts.append(f"Corrections / Follow-up Notes:\n{notes_block}")

    primary_body = "\n\n".join(p for p in primary_parts if p).strip()
    if not primary_body:
        primary_body = f"Post #{post.message_id}"

    records: list[ChunkRecord] = []
    chunk_idx = 0

    for piece in _split_recursive(primary_body, max_chars=PRIMARY_MAX_CHARS, overlap=400):
        # BM25 excludes the contextual header; include normalized text + hashtags
        bm25_raw = f"{piece}\n{' '.join(post.hashtags)}".strip()
        records.append(
            ChunkRecord(
                point_id=make_point_id(post.message_id, chunk_idx),
                message_id=post.message_id,
                chunk_idx=chunk_idx,
                chunk_type="primary",
                dense_text=f"{header}\n{piece}",
                bm25_text=normalize_persian_bm25(bm25_raw),
                payload={**base_payload, "chunk_idx": chunk_idx, "chunk_type": "primary", "text": piece},
            )
        )
        chunk_idx += 1

    # Secondary deep-context chunks from external web pages
    for web in post.web_extractions:
        md = (web.get("extracted_markdown") or "").strip()
        if not md:
            continue
        title = web.get("title") or web.get("url") or ""
        source_url = web.get("url") or ""
        for piece in _split_recursive(md):
            dense_piece = f"{header}\nSource: {title} ({source_url})\n{piece}"
            bm25_raw = f"{title}\n{piece}\n{' '.join(post.hashtags)}".strip()
            records.append(
                ChunkRecord(
                    point_id=make_point_id(post.message_id, chunk_idx),
                    message_id=post.message_id,
                    chunk_idx=chunk_idx,
                    chunk_type="web",
                    dense_text=dense_piece,
                    bm25_text=normalize_persian_bm25(bm25_raw),
                    payload={
                        **base_payload,
                        "chunk_idx": chunk_idx,
                        "chunk_type": "web",
                        "source_url": source_url,
                        "text": piece,
                    },
                )
            )
            chunk_idx += 1

    return records
