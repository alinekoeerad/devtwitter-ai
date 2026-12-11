"""CLI script for manual/cron GitHub ingestion (--dry-run inventory & --tiers support)."""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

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
from app.ingestion.chunking import build_post_chunks
from app.ingestion.github_sync import GitHubSyncClient, build_dry_run_inventory
from app.ingestion.schemas import EnrichedPost
from app.ingestion.text_parser import parse_raw_message, resolve_reply_threads
from app.utils.persian import normalize_persian_bm25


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


async def _embed_dense_batch(
    client: genai.Client, model: str, dim: int, texts: list[str]
) -> list[list[float]]:
    if not texts:
        return []
    result = await client.aio.models.embed_content(
        model=model,
        contents=texts,
        config=types.EmbedContentConfig(output_dimensionality=dim),
    )
    return [list(emb.values) for emb in result.embeddings]


async def run_sync(
    years: list[int] | None,
    tiers: set[str],
    limit: int | None,
    dry_run: bool,
    verify_query: str | None,
) -> None:
    settings = get_settings()
    gh = GitHubSyncClient(repo=settings.github_repo, github_token=settings.github_token)

    print(f"Discovering yearly JSON files from {settings.github_repo}...")
    available_files = await gh.discover_yearly_files()
    selected = [f for f in available_files if not years or f.year in years]
    if not selected:
        print("No matching yearly JSON files found.")
        return

    year_payloads: list[tuple[int, dict]] = []
    for meta in selected:
        print(f"Fetching {meta.name} (sha={meta.sha[:8]})...")
        payload = await gh.fetch_year_json(meta.download_url)
        year_payloads.append((meta.year, payload))

    if dry_run:
        inv = build_dry_run_inventory(year_payloads)
        print("\n=== DRY-RUN MEDIA & COST INVENTORY ===")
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
        print("Dry-run complete. No databases or APIs were mutated.")
        return

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is required in .env for live embedding and indexing.")

    if tiers - {"text"}:
        print(f"Note: Phase 1 indexes text/reply/poll layers; extra tiers {sorted(tiers - {'text'})} activate in Phase 2.")

    engine, session_maker = create_engine_and_session(settings.sqlite_db_path)
    await init_db(engine)

    qdrant = QdrantStore(settings)
    await qdrant.ensure_collection()
    bm25 = BM25Encoder()
    genai_client = genai.Client(api_key=settings.gemini_api_key)

    parsed_posts: list[EnrichedPost] = []
    for _year, payload in year_payloads:
        for raw_msg in payload.get("messages", []):
            post = parse_raw_message(raw_msg)
            if post is not None:
                parsed_posts.append(post)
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
        if prev is None or prev.raw_hash != post.raw_hash or prev.is_dirty:
            posts_to_index.append(post)

    # Also re-index existing parents marked dirty by new child replies
    parsed_ids = {p.message_id for p in posts_to_index}
    for parent_id in dirty_parent_ids:
        if parent_id not in parsed_ids and parent_id in existing_by_id:
            posts_to_index.append(existing_by_id[parent_id])

    print(f"Parsed {len(parsed_posts)} messages; indexing {len(posts_to_index)} new/edited/dirty posts...")

    # Short batched SQLite writes + Qdrant deterministic uuid5 upserts
    batch_size = settings.sqlite_batch_size
    for start in range(0, len(posts_to_index), batch_size):
        batch = posts_to_index[start : start + batch_size]
        for post in batch:
            chunks = build_post_chunks(post)
            dense_vecs = await _embed_dense_batch(
                genai_client,
                settings.embedding_model,
                settings.embedding_dim,
                [c.dense_text for c in chunks],
            )
            sparse_vecs = bm25.encode_batch([c.bm25_text for c in chunks])
            await qdrant.upsert_post_chunks(post.message_id, chunks, dense_vecs, sparse_vecs)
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

    # Update SyncState in a short transaction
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
        dense_q = (
            await _embed_dense_batch(
                genai_client, settings.embedding_model, settings.embedding_dim, [verify_query]
            )
        )[0]
        sparse_q = bm25.encode_batch([normalize_persian_bm25(verify_query)])[0]
        hits = await qdrant.hybrid_search(dense_q, sparse_q, limit=3)
        print(f"\nTop hits for '{verify_query}':")
        for hit in hits:
            p = hit["payload"]
            print(f"- Post #{p.get('message_id')} (score={hit['score']:.4f}): {(p.get('text') or '')[:100]}")

    await qdrant.close()
    await engine.dispose()
    print("Sync completed successfully.")


def main() -> None:
    parser = argparse.ArgumentParser(description="DevTwitter RAG ingestion CLI")
    parser.add_argument("--years", type=int, nargs="*", help="Years to sync (default: all)")
    parser.add_argument("--tiers", type=str, default="text", help="Comma-separated tiers (text,web,image,audio,video)")
    parser.add_argument("--limit", type=int, default=None, help="Max messages to process")
    parser.add_argument("--dry-run", action="store_true", help="Print media inventory & cost estimate only")
    parser.add_argument("--verify-query", type=str, default=None, help="Optional hybrid search check after sync")
    args = parser.parse_args()

    tiers = {t.strip().lower() for t in args.tiers.split(",") if t.strip()}
    asyncio.run(run_sync(args.years, tiers, args.limit, args.dry_run, args.verify_query))


if __name__ == "__main__":
    main()
