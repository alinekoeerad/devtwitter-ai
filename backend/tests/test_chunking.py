"""Unit tests for Post-to-Chunk Hierarchy, uuid5 determinism, Reply Threads, and stale cleanup."""

from unittest.mock import AsyncMock

import pytest
from qdrant_client import models

from app.config import Settings
from app.db.qdrant import QdrantStore
from app.ingestion.chunking import build_post_chunks, make_point_id
from app.ingestion.schemas import EnrichedPost
from app.ingestion.text_parser import parse_raw_message, resolve_reply_threads


def _sample_post(message_id: int = 8250, text: str = "معرفی ابزار Vite برای بیلد سریع") -> EnrichedPost:
    return EnrichedPost(
        message_id=message_id,
        year=2025,
        date_iso="2025-01-01T11:11:27",
        date_unixtime=1735717287,
        telegram_url=f"https://t.me/DevTwitter/{message_id}",
        hashtags=["#vite", "#nodejs"],
        content_types=["text", "link"],
        clean_text=text,
        normalized_text=text,
        raw_hash="abc123",
    )


def test_deterministic_uuid5_point_ids() -> None:
    id1 = make_point_id(8250, 0)
    id2 = make_point_id(8250, 0)
    id3 = make_point_id(8250, 1)
    assert id1 == id2
    assert id1 != id3


def test_bm25_excludes_contextual_header_while_dense_includes_it() -> None:
    post = _sample_post()
    chunks = build_post_chunks(post)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.dense_text.startswith("[Post #8250 | Date: 2025-01-01")
    assert "[Post #8250" not in chunk.bm25_text
    assert "Sources:" not in chunk.bm25_text
    assert "Vite" in chunk.bm25_text


def test_reply_thread_marks_parent_dirty_and_appends_correction_notes() -> None:
    parent = parse_raw_message(
        {
            "id": 8245,
            "type": "message",
            "date": "2025-01-01T10:00:00",
            "date_unixtime": "1735713600",
            "text": "نسخه قدیمی دستور docker-compose",
        }
    )
    child = parse_raw_message(
        {
            "id": 8250,
            "type": "message",
            "date": "2025-01-01T11:00:00",
            "date_unixtime": "1735717200",
            "reply_to_message_id": 8245,
            "text": "اصلاحیه: از docker compose استفاده کنید",
        }
    )
    assert parent is not None and child is not None

    dirty_ids = resolve_reply_threads([child], {8245: parent})
    assert 8245 in dirty_ids
    assert parent.is_dirty is True
    assert 8250 in parent.child_reply_ids
    assert any("8250" in note for note in parent.correction_notes)
    assert child.reply_context is not None and "8245" in child.reply_context


@pytest.mark.asyncio
async def test_qdrant_upsert_deletes_stale_points_first() -> None:
    settings = Settings(qdrant_mode="local", qdrant_path="./data/test_qdrant")
    store = QdrantStore(settings)
    call_order: list[str] = []

    async def fake_delete(*args, **kwargs):
        call_order.append("delete")

    async def fake_upsert(*args, **kwargs):
        call_order.append("upsert")

    store.client.delete = AsyncMock(side_effect=fake_delete)
    store.client.upsert = AsyncMock(side_effect=fake_upsert)

    chunks = build_post_chunks(_sample_post())
    await store.upsert_post_chunks(
        message_id=8250,
        chunks=chunks,
        dense_vectors=[[0.1] * settings.embedding_dim],
        sparse_vectors=[models.SparseVector(indices=[1], values=[1.0])],
    )
    assert call_order == ["delete", "upsert"]
