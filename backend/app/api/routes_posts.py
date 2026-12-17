"""Post detail and dynamic archive statistics endpoints."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from app.db.sqlite import PostModel, SyncStateModel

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
