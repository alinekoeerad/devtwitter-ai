"""Chat API endpoints (/chat and /chat/stream) with server-side sessions, bot auth, and slowapi."""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select

from app.api.routes_quota import check_and_consume_quota
from app.config import get_settings
from app.db.sqlite import ChatMessageModel, ChatSessionModel, PostModel
from app.rag.generator import ABSTENTION_MESSAGE
from app.rag.llm_client import use_request_llm_override, validate_gemini_model_name
from app.rag.retriever import RetrievedChunk

router = APIRouter(prefix="/api/v1", tags=["chat"])
limiter = Limiter(key_func=get_remote_address)


class ChatFilters(BaseModel):
    """Optional explicit search filters from Web UI or Bot."""

    year: int | None = None
    years: list[int] = Field(default_factory=list)
    content_types: list[str] = Field(default_factory=list)


def _resolve_explicit_years(filters: ChatFilters | None) -> list[int]:
    if not filters:
        return []
    merged: set[int] = {int(y) for y in (filters.years or []) if isinstance(y, int)}
    if filters.year is not None:
        merged.add(int(filters.year))
    return sorted(merged)


class ChatRequest(BaseModel):
    """Public chat request payload. Rejects client-supplied chat_history."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=128)
    filters: ChatFilters | None = None


def _resolve_and_authorize_session(
    session_id: str | None,
    x_bot_secret: str | None,
    expected_bot_secret: str,
) -> tuple[str, str]:
    """Validate session_id isolation: tg_* requires X-Bot-Secret; web gets UUIDv4."""
    if session_id and session_id.startswith("tg_"):
        if not x_bot_secret or x_bot_secret != expected_bot_secret:
            raise HTTPException(status_code=403, detail="Forbidden: invalid X-Bot-Secret for tg_* session.")
        return session_id, "telegram"
    if session_id:
        return session_id, "web"
    return str(uuid.uuid4()), "web"


async def _load_server_history(
    session_maker: Any,
    session_id: str,
    channel: str,
    max_turns: int,
) -> tuple[list[dict[str, str]], set[int]]:
    """Load sliding-window history and prior cited_post_ids strictly from SQLite."""
    async with session_maker() as db:
        sess = await db.get(ChatSessionModel, session_id)
        if sess is None:
            sess = ChatSessionModel(session_id=session_id, channel=channel)
            db.add(sess)
            await db.commit()

        rows = (
            await db.execute(
                select(ChatMessageModel)
                .where(ChatMessageModel.session_id == session_id)
                .order_by(ChatMessageModel.id.desc())
                .limit(max_turns * 2)
            )
        ).scalars().all()

    rows = list(reversed(rows))
    history = [{"role": r.role, "content": r.content} for r in rows]
    prior_cited: set[int] = set()
    for r in rows:
        for pid in r.cited_post_ids or []:
            prior_cited.add(int(pid))
    return history, prior_cited


async def _persist_turn(
    session_maker: Any,
    session_id: str,
    user_query: str,
    sanitized_assistant: str,
    cited_ids: list[int],
) -> None:
    """Persist user query and sanitized assistant response in SQLite."""
    async with session_maker() as db:
        sess = await db.get(ChatSessionModel, session_id)
        if sess is not None:
            sess.updated_at = datetime.now(timezone.utc)
        db.add(ChatMessageModel(session_id=session_id, role="user", content=user_query, cited_post_ids=[]))
        db.add(
            ChatMessageModel(
                session_id=session_id,
                role="assistant",
                content=sanitized_assistant,
                cited_post_ids=cited_ids,
            )
        )
        await db.commit()


async def _build_sources_payload(
    session_maker: Any,
    chunks: list[RetrievedChunk],
    cited_ids: list[int],
) -> list[dict[str, Any]]:
    """Build structured Source Card payloads for cited (or top retrieved) posts."""
    target_ids = cited_ids if cited_ids else []
    seen: set[int] = set()
    by_id: dict[int, RetrievedChunk] = {}
    for ch in chunks:
        if ch.message_id not in by_id:
            by_id[ch.message_id] = ch

    ordered_ids = [pid for pid in target_ids if pid not in seen and not seen.add(pid)]
    if not ordered_ids:
        return []

    async with session_maker() as db:
        rows = (
            await db.execute(select(PostModel).where(PostModel.message_id.in_(ordered_ids)))
        ).scalars().all()
        post_map = {r.message_id: r for r in rows}

    sources: list[dict[str, Any]] = []
    for pid in ordered_ids:
        post_row = post_map.get(pid)
        chunk = by_id.get(pid)
        raw_score = (chunk.rerank_score or chunk.final_score) if chunk is not None else None
        relevance_pct = (
            min(99, max(50, int(round(raw_score * 100)))) if raw_score is not None else None
        )
        matched_excerpt = chunk.text[:320] if chunk is not None else None
        if post_row is not None:
            sources.append(
                {
                    "message_id": post_row.message_id,
                    "year": post_row.year,
                    "date_iso": post_row.date_iso,
                    "telegram_url": post_row.telegram_url,
                    "content_types": post_row.content_types,
                    "external_urls": post_row.external_urls,
                    "snippet": (post_row.clean_text or "")[:280],
                    "relevance_pct": relevance_pct,
                    "matched_excerpt": matched_excerpt,
                }
            )
        elif chunk is not None:
            sources.append(
                {
                    "message_id": chunk.message_id,
                    "year": chunk.year,
                    "date_iso": chunk.date_iso,
                    "telegram_url": chunk.telegram_url,
                    "content_types": chunk.content_types,
                    "external_urls": chunk.external_urls,
                    "snippet": chunk.text[:280],
                    "relevance_pct": relevance_pct,
                    "matched_excerpt": matched_excerpt,
                }
            )
    return sources


def _rate_limit_str() -> str:
    return get_settings().chat_rate_limit


@router.post("/chat")
@limiter.limit(_rate_limit_str)
async def chat_sync(
    request: Request,
    body: ChatRequest,
    x_bot_secret: str | None = Header(default=None, alias="X-Bot-Secret"),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
    x_gemini_model: str | None = Header(default=None, alias="X-Gemini-Model"),
) -> dict[str, Any]:
    """Synchronous RAG chat endpoint."""
    t0 = time.perf_counter()
    state = request.app.state
    settings = state.settings

    try:
        validated_model = validate_gemini_model_name(x_gemini_model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session_id, channel = _resolve_and_authorize_session(
        body.session_id, x_bot_secret, settings.bot_internal_secret
    )
    is_owner = bool(x_admin_key and settings.admin_api_key and x_admin_key == settings.admin_api_key)
    is_byok = bool(x_gemini_api_key and x_gemini_api_key.strip())
    quota_info = await check_and_consume_quota(
        state.session_maker,
        request,
        settings,
        is_owner=is_owner,
        is_byok=is_byok,
        telegram_session_id=(session_id if channel == "telegram" else None),
    )

    history, prior_cited = await _load_server_history(
        state.session_maker, session_id, channel, settings.max_history_turns
    )

    with use_request_llm_override(x_gemini_api_key, validated_model):
        t_qa = time.perf_counter()
        analysis = await state.query_analyzer.analyze(
            query=body.query,
            history=history,
            explicit_year=body.filters.year if body.filters else None,
            explicit_years=_resolve_explicit_years(body.filters),
            explicit_content_types=body.filters.content_types if body.filters else None,
        )
        qa_ms = round((time.perf_counter() - t_qa) * 1000, 1)

        chunks: list[RetrievedChunk] = []
        abstained = False
        top_score = 0.0
        reranker_used = "none"
        ret_ms = 0.0

        if analysis.intent == "retrieve":
            t_ret = time.perf_counter()
            ret_res = await state.retriever.retrieve(analysis)
            ret_ms = round((time.perf_counter() - t_ret) * 1000, 1)
            chunks = ret_res.chunks
            abstained = ret_res.abstained
            top_score = ret_res.top_rerank_score
            reranker_used = ret_res.reranker_used

        if abstained:
            answer = ABSTENTION_MESSAGE
            cited_ids: list[int] = []
        else:
            allowed_ids = {c.message_id for c in chunks}
            if analysis.intent != "chitchat":
                allowed_ids |= prior_cited

            token_iter, cfilter = await state.generator.stream_verified(
                query=analysis.standalone_query,
                chunks=chunks,
                history=history,
                intent=analysis.intent,
                allowed_post_ids=allowed_ids,
            )
            parts = [tok async for tok in token_iter]
            answer = "".join(parts)
            cited_ids = cfilter.cited_ids

    await _persist_turn(state.session_maker, session_id, body.query, answer, cited_ids)
    sources = await _build_sources_payload(state.session_maker, chunks, cited_ids)
    total_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "session_id": session_id,
        "answer": answer,
        "sources": sources,
        "quota": quota_info,
        "query_metadata": {
            "intent": analysis.intent,
            "standalone_query": analysis.standalone_query,
            "abstained": abstained,
            "top_rerank_score": top_score,
            "reranker_used": reranker_used,
            "query_analysis_ms": qa_ms,
            "retrieval_ms": ret_ms,
            "total_ms": total_ms,
        },
    }


@router.post("/chat/stream")
@limiter.limit(_rate_limit_str)
async def chat_stream(
    request: Request,
    body: ChatRequest,
    x_bot_secret: str | None = Header(default=None, alias="X-Bot-Secret"),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
    x_gemini_model: str | None = Header(default=None, alias="X-Gemini-Model"),
) -> StreamingResponse:
    """Server-Sent Events (SSE) RAG chat endpoint with CitationStreamFilter."""
    t0 = time.perf_counter()
    state = request.app.state
    settings = state.settings

    try:
        validated_model = validate_gemini_model_name(x_gemini_model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session_id, channel = _resolve_and_authorize_session(
        body.session_id, x_bot_secret, settings.bot_internal_secret
    )
    is_owner = bool(x_admin_key and settings.admin_api_key and x_admin_key == settings.admin_api_key)
    is_byok = bool(x_gemini_api_key and x_gemini_api_key.strip())
    quota_info = await check_and_consume_quota(
        state.session_maker,
        request,
        settings,
        is_owner=is_owner,
        is_byok=is_byok,
        telegram_session_id=(session_id if channel == "telegram" else None),
    )

    history, prior_cited = await _load_server_history(
        state.session_maker, session_id, channel, settings.max_history_turns
    )

    with use_request_llm_override(x_gemini_api_key, validated_model):
        t_qa = time.perf_counter()
        analysis = await state.query_analyzer.analyze(
            query=body.query,
            history=history,
            explicit_year=body.filters.year if body.filters else None,
            explicit_years=_resolve_explicit_years(body.filters),
            explicit_content_types=body.filters.content_types if body.filters else None,
        )
        qa_ms = round((time.perf_counter() - t_qa) * 1000, 1)

        chunks: list[RetrievedChunk] = []
        abstained = False
        top_score = 0.0
        reranker_used = "none"
        ret_ms = 0.0

        if analysis.intent == "retrieve":
            t_ret = time.perf_counter()
            ret_res = await state.retriever.retrieve(analysis)
            ret_ms = round((time.perf_counter() - t_ret) * 1000, 1)
            chunks = ret_res.chunks
            abstained = ret_res.abstained
            top_score = ret_res.top_rerank_score
            reranker_used = ret_res.reranker_used

    async def _sse_events():
        ttft_ms: float | None = None
        try:
            if abstained:
                ttft_ms = round((time.perf_counter() - t0) * 1000, 1)
                yield f"event: token\ndata: {json.dumps({'text': ABSTENTION_MESSAGE}, ensure_ascii=False)}\n\n"
                await _persist_turn(state.session_maker, session_id, body.query, ABSTENTION_MESSAGE, [])
                meta = {
                    "session_id": session_id,
                    "sources": [],
                    "quota": quota_info,
                    "query_metadata": {
                        "intent": analysis.intent,
                        "abstained": True,
                        "top_rerank_score": top_score,
                        "reranker_used": reranker_used,
                        "query_analysis_ms": qa_ms,
                        "retrieval_ms": ret_ms,
                        "ttft_ms": ttft_ms,
                    },
                }
                yield f"event: sources\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"
                return

            allowed_ids = {c.message_id for c in chunks}
            if analysis.intent != "chitchat":
                allowed_ids |= prior_cited

            with use_request_llm_override(x_gemini_api_key, validated_model):
                token_iter, cfilter = await state.generator.stream_verified(
                    query=analysis.standalone_query,
                    chunks=chunks,
                    history=history,
                    intent=analysis.intent,
                    allowed_post_ids=allowed_ids,
                )

                async for tok in token_iter:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - t0) * 1000, 1)
                    yield f"event: token\ndata: {json.dumps({'text': tok}, ensure_ascii=False)}\n\n"

            sanitized = cfilter.sanitized_text
            await _persist_turn(state.session_maker, session_id, body.query, sanitized, cfilter.cited_ids)
            sources = await _build_sources_payload(state.session_maker, chunks, cfilter.cited_ids)
            meta = {
                "session_id": session_id,
                "sources": sources,
                "quota": quota_info,
                "query_metadata": {
                    "intent": analysis.intent,
                    "standalone_query": analysis.standalone_query,
                    "abstained": False,
                    "top_rerank_score": top_score,
                    "reranker_used": reranker_used,
                    "query_analysis_ms": qa_ms,
                    "retrieval_ms": ret_ms,
                    "ttft_ms": ttft_ms or round((time.perf_counter() - t0) * 1000, 1),
                },
            }
            yield f"event: sources\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            err_text = str(exc)
            if "503" in err_text or "UNAVAILABLE" in err_text:
                user_msg = "مدل Gemini موقتاً شلوغ است (503). لطفاً چند ثانیه بعد دوباره تلاش کنید."
            elif "429" in err_text or "RESOURCE_EXHAUSTED" in err_text:
                user_msg = "سهمیه API مدل موقتاً پر شده است (429). کمی بعد تلاش کنید یا کلید شخصی خود را تنظیم نمایید."
            elif "401" in err_text or "403" in err_text or "API_KEY" in err_text:
                user_msg = "کلید API نامعتبر است یا دسترسی لازم را ندارد."
            else:
                user_msg = f"خطا در تولید پاسخ: {type(exc).__name__}"
            yield f"event: error\ndata: {json.dumps({'message': user_msg}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _sse_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/sessions/{session_id}")
async def delete_session(
    request: Request,
    session_id: str,
    x_bot_secret: str | None = Header(default=None, alias="X-Bot-Secret"),
) -> dict[str, Any]:
    """Delete a server-side chat session and its messages (tg_* requires X-Bot-Secret)."""
    settings = request.app.state.settings
    _resolve_and_authorize_session(session_id, x_bot_secret, settings.bot_internal_secret)
    async with request.app.state.session_maker() as db:
        sess = await db.get(ChatSessionModel, session_id)
        if sess is not None:
            await db.delete(sess)
            await db.commit()
            return {"status": "deleted", "session_id": session_id}
    return {"status": "not_found", "session_id": session_id}
