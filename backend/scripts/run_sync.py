"""CLI script for manual/cron GitHub ingestion (--dry-run inventory & --tiers support)."""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import select

# Ensure backend root is importable when run directly
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.db.qdrant import BM25Encoder, QdrantStore
from app.db.sqlite import PostModel, SyncStateModel, create_engine_and_session, init_db
from app.ingestion.chunking import ChunkRecord, build_post_chunks
from app.ingestion.github_sync import GitHubSyncClient, build_dry_run_inventory
from app.ingestion.media_extractor import MediaExtractor
from app.ingestion.pipeline import enrich_post_with_extractors
from app.ingestion.schemas import EnrichedPost
from app.ingestion.text_parser import parse_raw_message, resolve_reply_threads
from app.ingestion.web_extractor import WebExtractor
from app.utils.persian import normalize_persian_bm25
from app.utils.retry import DailyCostTracker, retry_async


def _model_to_schema(row: PostModel) -> EnrichedPost:
    return EnrichedPost(
        message_id=row.message_id,
        year=row.year,
        date_iso=row.date_iso,
        date_unixtime=row.date_unixtime,
        telegram_url=row.telegram_url,
        reply_to_message_id=row.reply_to_message_id,
        child_reply_ids=list(row.child_reply_ids or []),
        forwarded_from=row.forwarded_from,
        hashtags=list(row.hashtags or []),
        external_urls=list(row.external_urls or []),
        content_types=list(row.content_types or []),
        reaction_score=row.reaction_score,
        clean_text=row.clean_text,
        normalized_text=row.normalized_text,
        reply_context=row.reply_context,
        correction_notes=list(row.correction_notes or []),
        media_extractions=list(row.media_extractions or []),
        web_extractions=list(row.web_extractions or []),
        poll_text=row.poll_text,
        raw_hash=row.raw_hash,
        is_dirty=row.is_dirty,
        updated_at=row.updated_at,
    )


async def _embed_dense_chunked(
    client: genai.Client,
    model: str,
    dim: int,
    texts: list[str],
    max_items: int = 40,
    max_chars_per_batch: int = 32000,
) -> tuple[list[list[float]], int]:
    """Embed texts grouped by character/token budget to stay under Gemini Free Tier TPM limits."""
    if not texts:
        return [], 0

    batches: list[list[str]] = []
    current_batch: list[str] = []
    current_chars = 0
    for text in texts:
        t_len = len(text)
        if current_batch and (len(current_batch) >= max_items or current_chars + t_len > max_chars_per_batch):
            batches.append(current_batch)
            current_batch = []
            current_chars = 0
        current_batch.append(text)
        current_chars += t_len
    if current_batch:
        batches.append(current_batch)

    vectors: list[list[float]] = []
    api_calls = 0
    for idx, slice_texts in enumerate(batches):
        if idx > 0:
            # Gentle pacing between bursts to respect 30k TPM Free Tier
            await asyncio.sleep(1.5)
        result = await retry_async(
            lambda st=slice_texts: client.aio.models.embed_content(
                model=model,
                contents=st,
                config=types.EmbedContentConfig(output_dimensionality=dim),
            )
        )
        vectors.extend(list(emb.values) for emb in result.embeddings)
        api_calls += 1
    return vectors, api_calls


async def run_sync(
    years: list[int] | None,
    tiers: set[str],
    limit: int | None,
    dry_run: bool,
    verify_query: str | None,
    web_concurrency: int | None,
) -> None:
    settings = get_settings()
    if web_concurrency is not None:
        settings = settings.model_copy(update={"max_concurrent_extractions": web_concurrency})

    gh = GitHubSyncClient(repo=settings.github_repo, github_token=settings.github_token)

    print(f"Discovering yearly JSON files from {settings.github_repo}...", flush=True)
    available_files = await gh.discover_yearly_files()
    selected = [f for f in available_files if not years or f.year in years]
    if not selected:
        print("No matching yearly JSON files found.", flush=True)
        return

    year_payloads: list[tuple[int, dict[str, Any]]] = []
    for meta in selected:
        print(f"Fetching {meta.name} (sha={meta.sha[:8]})...", flush=True)
        payload = await gh.fetch_year_json(meta.download_url)
        year_payloads.append((meta.year, payload))

    if dry_run:
        inv = build_dry_run_inventory(year_payloads)
        print("\n=== DRY-RUN MEDIA & COST INVENTORY ===", flush=True)
        print(f"Years:                     {inv.years}")
        print(f"Total messages:            {inv.total_messages}")
        print(f"Text-only messages:        {inv.text_only_count}")
        print(f"External URL posts:        {inv.external_url_count}")
        print(f"Photos:                    {inv.photo_count}")
        print(f"Audio/Voice:               {inv.audio_count}")
        print(f"Video/Animations:          {inv.video_count}")
        print(f"PDFs:                      {inv.pdf_count}")
        print(f"Other files:               {inv.other_file_count}")
        print(f"Polls:                     {inv.poll_count}")
        print(f"Est. audio/video volume:   ~{inv.estimated_audio_video_mb:.1f} MB")
        print(f"Est. embedding cost:       ~${inv.estimated_embedding_cost_usd:.4f}")
        print(f"Est. multimodal cost:      ~${inv.estimated_multimodal_cost_usd:.4f}")
        print("Dry-run complete. No databases or APIs were mutated.", flush=True)
        return

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is required in .env for live embedding and indexing.")

    engine, session_maker = create_engine_and_session(settings.sqlite_db_path)
    await init_db(engine)

    qdrant = QdrantStore(settings)
    await qdrant.ensure_collection()
    bm25 = BM25Encoder()
    genai_client = genai.Client(api_key=settings.gemini_api_key)
    cost_tracker = DailyCostTracker(max_cost_usd=settings.max_daily_ingestion_cost_usd)

    web_extractor = WebExtractor(settings, session_maker) if "web" in tiers else None
    media_extractor = (
        MediaExtractor(settings, session_maker, genai_client, cost_tracker)
        if (tiers & {"image", "file", "audio", "video"})
        else None
    )

    parsed_posts: list[EnrichedPost] = []
    raw_by_id: dict[int, tuple[dict[str, Any], str]] = {}
    for _year, payload in year_payloads:
        media_domain = str(payload.get("media_domain") or "https://media.dvtw.ir/")
        for raw_msg in payload.get("messages", []):
            post = parse_raw_message(raw_msg)
            if post is not None:
                parsed_posts.append(post)
                raw_by_id[post.message_id] = (raw_msg, media_domain)
                if limit and len(parsed_posts) >= limit:
                    break
        if limit and len(parsed_posts) >= limit:
            break

    async with session_maker() as session:
        existing_rows = (await session.execute(select(PostModel))).scalars().all()
        existing_by_id = {row.message_id: _model_to_schema(row) for row in existing_rows}

    dirty_parent_ids = resolve_reply_threads(parsed_posts, existing_by_id)

    posts_to_index: list[EnrichedPost] = []
    for post in parsed_posts:
        prev = existing_by_id.get(post.message_id)
        if prev is not None and prev.raw_hash == post.raw_hash:
            # Preserve prior extractions across layered --tiers runs
            if prev.web_extractions and not post.web_extractions:
                post.web_extractions = list(prev.web_extractions)
            if prev.media_extractions and not post.media_extractions:
                post.media_extractions = list(prev.media_extractions)

        needs_web = "web" in tiers and bool(post.external_urls) and not (prev and prev.web_extractions)
        needs_media = bool(tiers & {"image", "file", "audio", "video"}) and not (prev and prev.media_extractions)
        if prev is None or prev.raw_hash != post.raw_hash or prev.is_dirty or needs_web or needs_media:
            posts_to_index.append(post)

    parsed_ids = {p.message_id for p in posts_to_index}
    for parent_id in dirty_parent_ids:
        if parent_id not in parsed_ids and parent_id in existing_by_id:
            posts_to_index.append(existing_by_id[parent_id])

    total_to_index = len(posts_to_index)
    print(
        f"Parsed {len(parsed_posts)} messages (tiers={sorted(tiers)}); "
        f"indexing {total_to_index} new/edited/dirty/unenriched posts...",
        flush=True,
    )

    batch_size = settings.sqlite_batch_size
    total_batches = max(1, (total_to_index + batch_size - 1) // batch_size)
    total_embed_calls = 0
    total_chunks_indexed = 0
    indexed_posts = 0

    for batch_idx, start in enumerate(range(0, total_to_index, batch_size), start=1):
        batch = posts_to_index[start : start + batch_size]

        async def _enrich_one(p: EnrichedPost) -> None:
            raw_info = raw_by_id.get(p.message_id)
            if raw_info is not None:
                raw_msg, media_domain = raw_info
                await enrich_post_with_extractors(
                    raw_msg=raw_msg,
                    post=p,
                    media_domain=media_domain,
                    tiers=tiers,
                    web_extractor=web_extractor,
                    media_extractor=media_extractor,
                )

        await asyncio.gather(*(_enrich_one(p) for p in batch))

        # Build chunks for the entire batch and embed in large batches (max 80 per call)
        per_post_chunks: list[tuple[EnrichedPost, list[ChunkRecord]]] = []
        all_dense_texts: list[str] = []
        all_bm25_texts: list[str] = []
        for post in batch:
            chunks = build_post_chunks(post)
            per_post_chunks.append((post, chunks))
            for ch in chunks:
                all_dense_texts.append(ch.dense_text)
                all_bm25_texts.append(ch.bm25_text)

        cost_tracker.record(len(all_dense_texts) * 0.00001)
        all_dense_vecs, embed_calls = await _embed_dense_chunked(
            genai_client,
            settings.embedding_model,
            settings.embedding_dim,
            all_dense_texts,
        )
        all_sparse_vecs = bm25.encode_batch(all_bm25_texts)
        total_embed_calls += embed_calls
        total_chunks_indexed += len(all_dense_texts)

        offset = 0
        for post, chunks in per_post_chunks:
            n = len(chunks)
            await qdrant.upsert_post_chunks(
                post.message_id,
                chunks,
                all_dense_vecs[offset : offset + n],
                all_sparse_vecs[offset : offset + n],
            )
            offset += n
            post.is_dirty = False

        async with session_maker() as session:
            for post in batch:
                row = await session.get(PostModel, post.message_id)
                if row is None:
                    row = PostModel(message_id=post.message_id)
                    session.add(row)
                row.year = post.year
                row.date_iso = post.date_iso
                row.date_unixtime = post.date_unixtime
                row.telegram_url = post.telegram_url
                row.reply_to_message_id = post.reply_to_message_id
                row.child_reply_ids = post.child_reply_ids
                row.forwarded_from = post.forwarded_from
                row.hashtags = post.hashtags
                row.external_urls = post.external_urls
                row.content_types = post.content_types
                row.reaction_score = post.reaction_score
                row.clean_text = post.clean_text
                row.normalized_text = post.normalized_text
                row.reply_context = post.reply_context
                row.correction_notes = post.correction_notes
                row.media_extractions = post.media_extractions
                row.web_extractions = post.web_extractions
                row.poll_text = post.poll_text
                row.raw_hash = post.raw_hash
                row.is_dirty = False
                row.extraction_status = "indexed"
                row.updated_at = datetime.now(timezone.utc)
            await session.commit()

        indexed_posts += len(batch)
        print(
            f"Batch {batch_idx}/{total_batches}: indexed {indexed_posts}/{total_to_index} posts "
            f"({total_chunks_indexed} chunks, {total_embed_calls} embed API calls, "
            f"est. spend=${cost_tracker.spent_usd:.4f})",
            flush=True,
        )

    async with session_maker() as session:
        for meta in selected:
            state = await session.get(SyncStateModel, meta.name)
            if state is None:
                state = SyncStateModel(year_file=meta.name)
                session.add(state)
            state.github_sha = meta.sha
            if parsed_posts:
                state.last_message_id = max(p.message_id for p in parsed_posts)
            state.updated_at = datetime.now(timezone.utc)
        await session.commit()

    if verify_query:
        dense_q_list, _ = await _embed_dense_chunked(
            genai_client, settings.embedding_model, settings.embedding_dim, [verify_query]
        )
        sparse_q = bm25.encode_batch([normalize_persian_bm25(verify_query)])[0]
        hits = await qdrant.hybrid_search(dense_q_list[0], sparse_q, limit=3)
        print(f"\nTop hits for '{verify_query}':", flush=True)
        for hit in hits:
            p = hit["payload"]
            print(f"- Post #{p.get('message_id')} (score={hit['score']:.4f}): {(p.get('text') or '')[:100]}")

    await qdrant.close()
    await engine.dispose()
    print(
        f"Sync completed successfully: {indexed_posts} posts, {total_chunks_indexed} chunks, "
        f"{total_embed_calls} Gemini embed API calls, est. spend=${cost_tracker.spent_usd:.4f}.",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="DevTwitter RAG ingestion CLI")
    parser.add_argument("--years", type=int, nargs="*", help="Years to sync (default: all)")
    parser.add_argument("--tiers", type=str, default="text", help="Comma-separated tiers (text,web,image,audio,video)")
    parser.add_argument("--limit", type=int, default=None, help="Max messages to process")
    parser.add_argument("--dry-run", action="store_true", help="Print media inventory & cost estimate only")
    parser.add_argument("--verify-query", type=str, default=None, help="Optional hybrid search check after sync")
    parser.add_argument("--web-concurrency", type=int, default=10, help="Concurrent web extractions (default: 10)")
    args = parser.parse_args()

    tiers = {t.strip().lower() for t in args.tiers.split(",") if t.strip()}
    asyncio.run(run_sync(args.years, tiers, args.limit, args.dry_run, args.verify_query, args.web_concurrency))


if __name__ == "__main__":
    main()
