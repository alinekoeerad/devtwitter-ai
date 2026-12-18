"""Post detail, popular questions, and dynamic archive statistics endpoints."""

import re
from collections import Counter
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select

from app.db.sqlite import ChatMessageModel, PostModel, SyncStateModel
from app.utils.persian import normalize_persian_display

router = APIRouter(prefix="/api/v1", tags=["posts"])


@router.get("/posts/{message_id}")
async def get_post(request: Request, message_id: int) -> dict[str, Any]:
    """Fetch full enriched details of a specific channel post."""
    async with request.app.state.session_maker() as db:
        row = await db.get(PostModel, message_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"Post #{message_id} not found.")

        reply_ids = [int(pid) for pid in (row.child_reply_ids or [])]
        replies: list[dict[str, Any]] = []
        if reply_ids:
            reply_rows = (
                await db.execute(
                    select(PostModel)
                    .where(PostModel.message_id.in_(reply_ids))
                    .order_by(PostModel.date_unixtime.asc())
                )
            ).scalars().all()
            replies = [
                {
                    "message_id": r.message_id,
                    "date_iso": r.date_iso,
                    "clean_text": r.clean_text,
                }
                for r in reply_rows
            ]

        return {
            "message_id": row.message_id,
            "year": row.year,
            "date_iso": row.date_iso,
            "telegram_url": row.telegram_url,
            "reply_to_message_id": row.reply_to_message_id,
            "child_reply_ids": row.child_reply_ids,
            "replies": replies,
            "forwarded_from": row.forwarded_from,
            "hashtags": row.hashtags,
            "external_urls": row.external_urls,
            "content_types": row.content_types,
            "reaction_score": row.reaction_score,
            "clean_text": row.clean_text,
            "reply_context": row.reply_context,
            "correction_notes": row.correction_notes,
            "media_extractions": row.media_extractions,
            "web_extractions": row.web_extractions,
            "poll_text": row.poll_text,
        }


@router.get("/stats")
async def get_stats(request: Request) -> dict[str, Any]:
    """Return dynamic indexed post counts per year, content-type breakdown, and last sync time."""
    async with request.app.state.session_maker() as db:
        year_rows = (
            await db.execute(
                select(PostModel.year, func.count(PostModel.message_id))
                .group_by(PostModel.year)
                .order_by(PostModel.year.desc())
            )
        ).all()

        all_types_rows = (await db.execute(select(PostModel.content_types))).scalars().all()
        last_sync = (
            await db.execute(select(func.max(SyncStateModel.updated_at)))
        ).scalar_one_or_none()

    years = [{"year": int(y), "count": int(cnt)} for y, cnt in year_rows if y]
    type_counts: dict[str, int] = {}
    for ctypes in all_types_rows:
        for ct in ctypes or []:
            type_counts[ct] = type_counts.get(ct, 0) + 1

    return {
        "total_posts": sum(item["count"] for item in years),
        "years": years,
        "content_types": type_counts,
        "last_sync_at": last_sync.isoformat() if last_sync else None,
    }


_SKIP_POPULAR_PREFIXES = (
    "سلام",
    "خوبی",
    "ممنون",
    "مرسی",
    "همین‌ها",
    "همین ها",
    "یه ابزار",
    "یه جایگزین",
    "یه مثال",
    "پست شماره",
    "دستور پخت",
)

_FALLBACK_POPULAR_QUESTIONS = [
    "ابزارهای سبک برای مانیتورینگ کانتینرهای Docker در کانال چیست؟",
    "ابزارهای جایگزین Postman که در کانال معرفی شده چیست؟",
    "نکات مهم بهینه‌سازی Vite و ابزارهای بیلد جاوااسکریپت در کانال چیست؟",
]


def _short_button_label(text: str, max_len: int = 42) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_len:
        return clean
    cut = clean.rfind(" ", 0, max_len - 1)
    if cut <= 12:
        cut = max_len - 1
    return clean[:cut].rstrip(" ،,") + "…"


def _extract_popular_questions(raw_queries: list[str], limit: int = 3) -> list[dict[str, Any]]:
    """Aggregate and rank top real user questions while filtering chitchat and vague follow-ups."""
    counts: Counter[str] = Counter()
    display_by_key: dict[str, str] = {}

    for raw in raw_queries:
        text = re.sub(r"\s+", " ", (raw or "").strip())
        if len(text) < 12 or len(text) > 160 or text.startswith("/"):
            continue
        norm = normalize_persian_display(text).lower()
        if any(norm.startswith(prefix) for prefix in _SKIP_POPULAR_PREFIXES):
            continue
        key = norm.rstrip("؟?!.، ")
        if not key:
            continue
        counts[key] += 1
        if key not in display_by_key or len(text) < len(display_by_key[key]):
            display_by_key[key] = text

    results: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for key, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], -len(display_by_key[kv[0]]))):
        q = display_by_key[key]
        results.append({"query": q, "label": _short_button_label(q), "count": cnt})
        seen_keys.add(key)
        if len(results) >= limit:
            break

    for fallback in _FALLBACK_POPULAR_QUESTIONS:
        if len(results) >= limit:
            break
        fb_key = normalize_persian_display(fallback).lower().rstrip("؟?!.، ")
        if fb_key not in seen_keys:
            results.append({"query": fallback, "label": _short_button_label(fallback), "count": 0})
            seen_keys.add(fb_key)

    return results[:limit]


@router.get("/popular-questions")
async def get_popular_questions(
    request: Request,
    limit: int = Query(default=3, ge=1, le=10),
) -> dict[str, Any]:
    """Return the most frequently asked real user questions from chat history."""
    async with request.app.state.session_maker() as db:
        rows = (
            await db.execute(
                select(ChatMessageModel.content).where(ChatMessageModel.role == "user")
            )
        ).scalars().all()
    items = _extract_popular_questions(list(rows), limit=limit)
    return {"questions": items}
