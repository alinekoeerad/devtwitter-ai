"""Unit tests for smart media pre-filtering and offline media_cache_io.py JSONL bridge."""

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.db.sqlite import PostModel, create_engine_and_session, init_db
from app.ingestion.media_extractor import should_extract_media
from scripts.media_cache_io import export_pending_media, import_media_cache


def test_smart_media_prefiltering() -> None:
    settings = Settings(
        skip_animations=True,
        skip_banner_images_with_links=True,
        image_ocr_max_caption_chars=300,
    )

    # 1. Skip GIF animations & stickers
    ok, reason = should_extract_media({"media_type": "animation"}, "funny gif", [], settings)
    assert not ok and reason == "skipped_animation"

    ok, reason = should_extract_media({"media_type": "sticker"}, "", [], settings)
    assert not ok and reason == "skipped_sticker"

    # 2. Skip long-caption news banner with external link
    long_caption = "A" * 350
    ok, reason = should_extract_media(
        {"photo": "photos/banner.jpg"}, long_caption, ["https://example.com/news"], settings
    )
    assert not ok and reason == "skipped_banner_with_link"

    # 3. Allow short-caption screenshot/OCR image
    ok, reason = should_extract_media(
        {"photo": "photos/code.jpg"}, "خطای Docker Compose", [], settings
    )
    assert ok and reason == "actionable"


@pytest.mark.asyncio
async def test_export_and_idempotent_import_marks_post_dirty(tmp_path: Path) -> None:
    db_path = tmp_path / "test_media.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    # Seed Post #8250 in SQLite
    async with session_maker() as session:
        session.add(
            PostModel(
                message_id=8250,
                year=2025,
                date_iso="2025-01-01T11:11:27",
                date_unixtime=1735717287,
                telegram_url="https://t.me/DevTwitter/8250",
                clean_text="اسکرین‌شات خطا",
                normalized_text="اسکرین شات خطا",
                raw_hash="hash8250",
                is_dirty=False,
            )
        )
        await session.commit()

    payloads = [
        {
            "media_domain": "https://media.dvtw.ir/",
            "messages": [
                {
                    "id": 8250,
                    "type": "message",
                    "date": "2025-01-01T11:11:27",
                    "date_unixtime": "1735717287",
                    "text": "اسکرین‌شات خطا",
                    "photo": "photos/error_8250.jpg",
                },
                {
                    "id": 8251,
                    "type": "message",
                    "date": "2025-01-01T11:12:00",
                    "date_unixtime": "1735717320",
                    "text": "GIF",
                    "media_type": "animation",
                    "file": "animations/skip.mp4",
                },
            ],
        }
    ]

    manifest_path = tmp_path / "media_manifest.jsonl"
    settings = Settings(skip_animations=True)
    exported_count = await export_pending_media(session_maker, payloads, manifest_path, settings)
    assert exported_count == 1

    manifest_item = json.loads(manifest_path.read_text(encoding="utf-8").strip())
    assert manifest_item["message_id"] == 8250
    assert manifest_item["media_url"] == "https://media.dvtw.ir/photos/error_8250.jpg"
    assert manifest_item["media_type"] == "photo"
    assert "content_hash" in manifest_item
    assert manifest_item["caption_length"] > 0

    cache_path = tmp_path / "media_cache.jsonl"
    cache_record = {
        "message_id": 8250,
        "content_hash": manifest_item["content_hash"],
        "media_path": "photos/error_8250.jpg",
        "media_type": "photo",
        "ocr_or_transcript": "Error: ECONNREFUSED 127.0.0.1:6333",
        "summary": "خطای اتصال به پورت 6333 Qdrant",
        "status": "ok",
    }
    cache_path.write_text(json.dumps(cache_record, ensure_ascii=False) + "\n", encoding="utf-8")

    # Import twice to verify idempotency
    stats1 = await import_media_cache(session_maker, cache_path)
    stats2 = await import_media_cache(session_maker, cache_path)
    assert stats1["imported"] == 1 and stats1["dirty_posts"] == 1
    assert stats2["imported"] == 1

    async with session_maker() as session:
        post_row = await session.get(PostModel, 8250)
        assert post_row is not None
        assert post_row.is_dirty is True
        assert len(post_row.media_extractions) == 1
        assert "ECONNREFUSED" in post_row.media_extractions[0]["ocr_or_transcript"]

    await engine.dispose()


@pytest.mark.asyncio
async def test_web_extractor_concurrent_duplicate_urls_no_integrity_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Concurrent extraction of identical URLs must coalesce and never raise IntegrityError."""
    import asyncio
    from app.ingestion.web_extractor import WebExtractor

    db_path = tmp_path / "web_race.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    extractor = WebExtractor(Settings(max_concurrent_extractions=8), session_maker)
    calls = 0

    async def fake_fetch(url: str) -> tuple[str, str]:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.02)
        return ("Vue School", "Free weekend article")

    monkeypatch.setattr(extractor, "_fetch_web_article", fake_fetch)

    target_url = "https://vueschool.io/free-weekend"
    results = await extractor.extract_urls([target_url, target_url, target_url])

    assert len(results) == 3
    assert all(r["status"] == "ok" for r in results)
    assert calls == 1

    await engine.dispose()
