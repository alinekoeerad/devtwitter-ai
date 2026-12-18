"""Tests for server-side daily quota, owner bypass, BYOK model validation, and live model discovery."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import routes_quota
from app.config import Settings
from app.db.sqlite import create_engine_and_session, init_db
from app.rag.llm_client import validate_gemini_model_name


def _fake_request(ip: str = "203.0.113.10") -> SimpleNamespace:
    return SimpleNamespace(headers={}, client=SimpleNamespace(host=ip))


@pytest.mark.asyncio
async def test_server_daily_quota_enforced_and_bypassed(tmp_path: Path) -> None:
    """Free users hit 429 at limit, while owner and BYOK bypass quota."""
    db_path = tmp_path / "quota.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    settings = Settings(default_daily_free_quota=2, admin_api_key="owner-secret")
    req = _fake_request("198.51.100.7")

    q1 = await routes_quota.check_and_consume_quota(
        session_maker, req, settings, is_owner=False, is_byok=False, telegram_session_id=None
    )
    assert q1["mode"] == "free"
    assert q1["used"] == 1
    assert q1["remaining"] == 1

    q2 = await routes_quota.check_and_consume_quota(
        session_maker, req, settings, is_owner=False, is_byok=False, telegram_session_id=None
    )
    assert q2["used"] == 2
    assert q2["remaining"] == 0

    with pytest.raises(HTTPException) as exc_info:
        await routes_quota.check_and_consume_quota(
            session_maker, req, settings, is_owner=False, is_byok=False, telegram_session_id=None
        )
    assert exc_info.value.status_code == 429
    assert exc_info.value.detail["code"] == "quota_exceeded"

    # Owner and BYOK bypass quota even after free limit is exhausted
    owner_q = await routes_quota.check_and_consume_quota(
        session_maker, req, settings, is_owner=True, is_byok=False, telegram_session_id=None
    )
    assert owner_q["mode"] == "owner"
    assert owner_q["remaining"] is None

    byok_q = await routes_quota.check_and_consume_quota(
        session_maker, req, settings, is_owner=False, is_byok=True, telegram_session_id=None
    )
    assert byok_q["mode"] == "byok"
    assert byok_q["remaining"] is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_telegram_per_chat_quota_isolation_and_byok_bypass(tmp_path: Path) -> None:
    """Telegram chats from the same bot IP have independent daily quotas and BYOK/owner bypass."""
    db_path = tmp_path / "tg_quota.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    settings = Settings(
        default_daily_free_quota=2,
        admin_api_key="owner-secret",
        bot_internal_secret="bot-sec",
    )
    same_bot_ip_req = _fake_request("172.18.0.5")

    # Exhaust tg_1001 quota
    await routes_quota.check_and_consume_quota(
        session_maker,
        same_bot_ip_req,
        settings,
        is_owner=False,
        is_byok=False,
        telegram_session_id="tg_1001",
    )
    await routes_quota.check_and_consume_quota(
        session_maker,
        same_bot_ip_req,
        settings,
        is_owner=False,
        is_byok=False,
        telegram_session_id="tg_1001",
    )
    with pytest.raises(HTTPException) as exc_info:
        await routes_quota.check_and_consume_quota(
            session_maker,
            same_bot_ip_req,
            settings,
            is_owner=False,
            is_byok=False,
            telegram_session_id="tg_1001",
        )
    assert exc_info.value.status_code == 429
    assert exc_info.value.detail["code"] == "quota_exceeded"

    # tg_1002 from the exact same IP still has its own fresh quota
    other_chat_q = await routes_quota.check_and_consume_quota(
        session_maker,
        same_bot_ip_req,
        settings,
        is_owner=False,
        is_byok=False,
        telegram_session_id="tg_1002",
    )
    assert other_chat_q["mode"] == "free"
    assert other_chat_q["used"] == 1
    assert other_chat_q["remaining"] == 1

    # tg_1001 bypasses quota with personal BYOK key or owner key
    byok_q = await routes_quota.check_and_consume_quota(
        session_maker,
        same_bot_ip_req,
        settings,
        is_owner=False,
        is_byok=True,
        telegram_session_id="tg_1001",
    )
    assert byok_q["mode"] == "byok"
    assert byok_q["remaining"] is None

    # GET /api/v1/quota?session_id=tg_1001 requires X-Bot-Secret
    app = FastAPI()
    app.include_router(routes_quota.router)
    app.state.settings = settings
    app.state.session_maker = session_maker

    with TestClient(app) as client:
        res_forbidden = client.get("/api/v1/quota?session_id=tg_1001")
        assert res_forbidden.status_code == 403

        res_ok = client.get(
            "/api/v1/quota?session_id=tg_1001",
            headers={"X-Bot-Secret": "bot-sec"},
        )
        assert res_ok.status_code == 200
        data = res_ok.json()
        assert data["mode"] == "free"
        assert data["used"] == 2
        assert data["remaining"] == 0

    await engine.dispose()


def test_validate_gemini_model_name() -> None:
    """Model validator allows future gemini-* IDs and rejects non-Gemini/malformed IDs."""
    assert validate_gemini_model_name("gemini-2.5-flash") == "gemini-2.5-flash"
    assert validate_gemini_model_name("models/gemini-3.0-pro-exp") == "gemini-3.0-pro-exp"
    assert validate_gemini_model_name("  ") is None

    with pytest.raises(ValueError):
        validate_gemini_model_name("gpt-4o")
    with pytest.raises(ValueError):
        validate_gemini_model_name("gemini-2.5/../../secret")


def test_models_endpoint_filters_and_rejects_bad_user_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/v1/models filters non-chat models and returns 401 for invalid user BYOK keys."""
    routes_quota._model_cache.clear()
    app = FastAPI()
    app.include_router(routes_quota.router)
    app.state.settings = Settings(gemini_api_key="server-key", primary_llm_model="gemini-2.5-flash")
    app.state.session_maker = MagicMock()

    fake_models = [
        SimpleNamespace(
            name="models/gemini-2.5-flash",
            display_name="Gemini 2.5 Flash",
            description="Fast model",
            supported_actions=["generateContent"],
            input_token_limit=1000000,
            output_token_limit=8192,
        ),
        SimpleNamespace(
            name="models/gemini-embedding-001",
            display_name="Embedding",
            description="Embeddings",
            supported_actions=["embedContent"],
            input_token_limit=2048,
            output_token_limit=0,
        ),
        SimpleNamespace(
            name="models/gemini-3.0-pro-preview",
            display_name="Gemini 3.0 Pro Preview",
            description="Future model",
            supported_actions=["generateContent"],
            input_token_limit=2000000,
            output_token_limit=16384,
        ),
    ]

    class FakeGenAI:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key
            self.models = SimpleNamespace(list=self._list)

        def _list(self):
            if self.api_key == "bad-user-key":
                raise RuntimeError("API_KEY_INVALID")
            return fake_models

    monkeypatch.setattr(routes_quota.genai, "Client", FakeGenAI)

    with TestClient(app) as client:
        res_ok = client.get("/api/v1/models")
        assert res_ok.status_code == 200
        ids = [m["id"] for m in res_ok.json()["models"]]
        assert "gemini-2.5-flash" in ids
        assert "gemini-3.0-pro-preview" in ids
        assert "gemini-embedding-001" not in ids

        res_bad = client.get("/api/v1/models", headers={"X-Gemini-Api-Key": "bad-user-key"})
        assert res_bad.status_code == 401


@pytest.mark.asyncio
async def test_build_sources_payload_uses_rerank_score(tmp_path: Path) -> None:
    """_build_sources_payload must read rerank_score/final_score from RetrievedChunk without AttributeError."""
    from app.api.routes_chat import _build_sources_payload
    from app.rag.retriever import RetrievedChunk

    db_path = tmp_path / "sources.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    chunk = RetrievedChunk(
        message_id=8250,
        year=2025,
        date_iso="2025-01-01T12:00:00",
        telegram_url="https://t.me/DevTwitter/8250",
        rerank_score=0.92,
        final_score=0.95,
        text="Dozzle is a lightweight log viewer for Docker containers.",
    )
    sources = await _build_sources_payload(session_maker, [chunk], [8250])
    assert len(sources) == 1
    assert sources[0]["message_id"] == 8250
    assert sources[0]["relevance_pct"] == 92
    assert "Dozzle" in sources[0]["matched_excerpt"]

    await engine.dispose()


@pytest.mark.asyncio
async def test_delete_session_endpoint_and_tg_auth(tmp_path: Path) -> None:
    """DELETE /api/v1/sessions/{id} deletes web sessions and rejects unauthorized tg_* calls."""
    from app.api import routes_chat
    from app.db.sqlite import ChatSessionModel

    db_path = tmp_path / "sess_del.db"
    engine, session_maker = create_engine_and_session(str(db_path))
    await init_db(engine)

    async with session_maker() as db:
        db.add(ChatSessionModel(session_id="web-abc-123", channel="web"))
        await db.commit()

    app = FastAPI()
    app.include_router(routes_chat.router)
    app.state.settings = Settings(bot_internal_secret="bot-sec")
    app.state.session_maker = session_maker

    with TestClient(app) as client:
        res_del = client.delete("/api/v1/sessions/web-abc-123")
        assert res_del.status_code == 200
        assert res_del.json()["status"] == "deleted"

        res_tg_forbidden = client.delete("/api/v1/sessions/tg_999")
        assert res_tg_forbidden.status_code == 403

    await engine.dispose()
