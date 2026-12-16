"""Orchestrates web & multimodal extraction for EnrichedPost objects."""

from typing import Any

from app.ingestion.media_extractor import MediaExtractor
from app.ingestion.schemas import EnrichedPost
from app.ingestion.web_extractor import WebExtractor
from app.utils.persian import normalize_persian_bm25


async def enrich_post_with_extractors(
    raw_msg: dict[str, Any],
    post: EnrichedPost,
    media_domain: str,
    tiers: set[str],
    web_extractor: WebExtractor | None,
    media_extractor: MediaExtractor | None,
) -> EnrichedPost:
    """Enrich an EnrichedPost with cached web and media extractions according to tiers."""
    if "web" in tiers and web_extractor is not None and post.external_urls:
        post.web_extractions = await web_extractor.extract_urls(post.external_urls)

    if media_extractor is not None and (tiers & {"image", "file", "audio", "video"}):
        post.media_extractions = await media_extractor.extract_message_media(
            raw_msg=raw_msg,
            media_domain=media_domain,
            tiers=tiers,
            clean_text=post.clean_text,
            external_urls=post.external_urls,
        )

    # Refresh BM25-ready normalized_text with extracted media summaries
    extra_parts = [
        m.get("ocr_or_transcript") or m.get("summary") or ""
        for m in post.media_extractions
        if m.get("status") == "ok"
    ]
    combined = "\n".join([post.clean_text, *extra_parts]).strip()
    post.normalized_text = normalize_persian_bm25(combined)
    return post
