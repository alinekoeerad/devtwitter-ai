"""Export uncached historical media manifests and import offline GPU MediaCache results."""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings
from app.db.sqlite import MediaCacheModel, PostModel, create_engine_and_session, init_db
from app.ingestion.github_sync import GitHubSyncClient
from app.ingestion.media_extractor import media_sha256, should_extract_media
from app.ingestion.text_parser import parse_raw_message


async def export_pending_media(
    session_maker: async_sessionmaker[AsyncSession],
    year_payloads: list[dict[str, Any]],
    output_path: Path,
    settings: Settings,
) -> int:
    """Export uncached, smart-filtered media items to media_manifest.jsonl."""
    async with session_maker() as session:
        cached_keys = set(
            (await session.execute(select(MediaCacheModel.media_hash))).scalars().all()
        )

    exported = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        for payload in year_payloads:
            media_domain = str(payload.get("media_domain") or "https://media.dvtw.ir/")
            for raw_msg in payload.get("messages", []):
                post = parse_raw_message(raw_msg)
                if post is None:
                    continue

                allowed, _reason = should_extract_media(
                    raw_msg, post.clean_text, post.external_urls, settings
                )
                if not allowed:
                    continue

                candidates: list[tuple[str, str]] = []
                if raw_msg.get("photo"):
                    candidates.append((str(raw_msg["photo"]), "photo"))
                if raw_msg.get("file"):
                    mtype = str(raw_msg.get("media_type") or "")
                    mime = str(raw_msg.get("mime_type") or "")
                    if mtype in {"voice_message", "audio_file"} or mime.startswith("audio/"):
                        candidates.append((str(raw_msg["file"]), "audio"))
                    elif mtype == "video_file" or mime.startswith("video/"):
                        candidates.append((str(raw_msg["file"]), "video"))
                    elif mime.startswith("image/"):
                        candidates.append((str(raw_msg["file"]), "image"))

                for rel_path, mtype in candidates:
                    key = media_sha256(rel_path, mtype)
                    if key in cached_keys:
                        continue
                    record = {
                        "message_id": post.message_id,
                        "media_url": urljoin(media_domain, rel_path.lstrip("/")),
                        "media_path": rel_path,
                        "media_type": mtype,
                        "content_hash": key,
                        "caption_length": len(post.clean_text),
                    }
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    exported += 1

    return exported


async def import_media_cache(
    session_maker: async_sessionmaker[AsyncSession],
    input_path: Path,
) -> dict[str, int]:
    """Idempotently upsert offline GPU extractions into MediaCache and mark affected posts is_dirty=True."""
    imported = 0
    dirty_posts = 0
    skipped = 0

    lines = input_path.read_text(encoding="utf-8").splitlines()
    async with session_maker() as session:
        for line in lines:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            content_hash = item.get("content_hash")
            media_path = item.get("media_path", "")
            media_type = item.get("media_type", "photo")
            if not content_hash:
                skipped += 1
                continue

            row = await session.get(MediaCacheModel, content_hash)
            if row is None:
                row = MediaCacheModel(
                    media_hash=content_hash,
                    media_path=media_path,
                    media_type=media_type,
                )
                session.add(row)
            row.ocr_or_transcript = str(item.get("ocr_or_transcript", ""))[:20000]
            row.summary = str(item.get("summary", ""))[:8000]
            row.status = str(item.get("status", "ok"))
            row.error_reason = item.get("error_reason")
            row.updated_at = datetime.now(timezone.utc)
            imported += 1

            message_id = item.get("message_id")
            if message_id is not None:
                post_row = await session.get(PostModel, int(message_id))
                if post_row is not None:
                    existing_media = list(post_row.media_extractions or [])
                    entry = {
                        "type": media_type,
                        "filename": Path(media_path).name if media_path else media_type,
                        "ocr_or_transcript": row.ocr_or_transcript,
                        "summary": row.summary,
                        "status": row.status,
                    }
                    # Idempotent replace by (type, filename)
                    filtered = [
                        m
                        for m in existing_media
                        if not (m.get("type") == entry["type"] and m.get("filename") == entry["filename"])
                    ]
                    filtered.append(entry)
                    post_row.media_extractions = filtered
                    post_row.is_dirty = True
                    post_row.updated_at = datetime.now(timezone.utc)
                    dirty_posts += 1

        await session.commit()

    return {"imported": imported, "dirty_posts": dirty_posts, "skipped": skipped}


async def _async_main(args: argparse.Namespace) -> None:
    settings = get_settings()
    engine, session_maker = create_engine_and_session(settings.sqlite_db_path)
    await init_db(engine)

    if args.export_pending:
        gh = GitHubSyncClient(repo=settings.github_repo, github_token=settings.github_token)
        available = await gh.discover_yearly_files()
        selected = [f for f in available if not args.years or f.year in args.years]
        payloads = [await gh.fetch_year_json(meta.download_url) for meta in selected]
        count = await export_pending_media(session_maker, payloads, Path(args.export_pending), settings)
        print(f"Exported {count} pending media items to {args.export_pending}")

    if args.import_cache:
        stats = await import_media_cache(session_maker, Path(args.import_cache))
        print(f"Imported media cache: {stats}")

    await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline MediaCache JSONL export/import tool")
    parser.add_argument("--export-pending", type=str, help="Path to write pending media_manifest.jsonl")
    parser.add_argument("--import-cache", type=str, help="Path to read completed media_cache.jsonl")
    parser.add_argument("--years", type=int, nargs="*", help="Filter years when exporting pending media")
    args = parser.parse_args()

    if not args.export_pending and not args.import_cache:
        parser.error("Provide --export-pending and/or --import-cache")
    asyncio.run(_async_main(args))


if __name__ == "__main__":
    main()
