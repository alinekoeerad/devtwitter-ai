"""Server-side daily free quota, owner bypass, and live Gemini model discovery."""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from google import genai
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.config import Settings
from app.db.sqlite import DailyQuotaModel

router = APIRouter(prefix="/api/v1", tags=["quota"])

_MODEL_CACHE_TTL_SECONDS = 3600
_model_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

_EXCLUDED_MODEL_FRAGMENTS = (
    "embedding",
    "tts",
    "imagen",
    "veo",
    "aqa",
    "bison",
    "native-audio",
    "robotics",
    "computer-use",
    "deep-research",
)


def _utc_day_and_reset() -> tuple[str, str, int]:
    now = datetime.now(timezone.utc)
    next_midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    reset_in = max(0, int((next_midnight - now).total_seconds()))
    return now.strftime("%Y-%m-%d"), next_midnight.isoformat(), reset_in


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_client_quota_key(
    request: Request, *, telegram_session_id: str | None = None
) -> tuple[str, str, int]:
    """Return (hashed_quota_key, reset_at_iso, reset_in_seconds) for the current UTC day."""
    day_str, reset_at_iso, reset_in = _utc_day_and_reset()
    subject = telegram_session_id if telegram_session_id else _client_ip(request)
    raw = f"{subject}:{day_str}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return digest, reset_at_iso, reset_in


async def get_quota_status(
    session_maker: Any,
    request: Request,
    settings: Settings,
    *,
    is_owner: bool,
    is_byok: bool,
    telegram_session_id: str | None = None,
) -> dict[str, Any]:
    """Read current quota status without consuming a turn."""
    quota_key, reset_at_iso, reset_in = get_client_quota_key(
        request, telegram_session_id=telegram_session_id
    )
    if is_byok:
        return {
            "mode": "byok",
            "limit": None,
            "used": 0,
            "remaining": None,
            "reset_at_iso": reset_at_iso,
            "reset_in_seconds": reset_in,
            "owner_valid": is_owner,
        }
    if is_owner:
        return {
            "mode": "owner",
            "limit": None,
            "used": 0,
            "remaining": None,
            "reset_at_iso": reset_at_iso,
            "reset_in_seconds": reset_in,
            "owner_valid": True,
        }

    limit = max(1, settings.default_daily_free_quota)
    async with session_maker() as db:
        row = await db.get(DailyQuotaModel, quota_key)
        used = int(row.used_count) if row is not None else 0

    return {
        "mode": "free",
        "limit": limit,
        "used": used,
        "remaining": max(0, limit - used),
        "reset_at_iso": reset_at_iso,
        "reset_in_seconds": reset_in,
        "owner_valid": False,
    }


async def check_and_consume_quota(
    session_maker: Any,
    request: Request,
    settings: Settings,
    *,
    is_owner: bool,
    is_byok: bool,
    telegram_session_id: str | None = None,
) -> dict[str, Any]:
    """Enforce and atomically increment server-side daily free quota when applicable."""
    quota_key, reset_at_iso, reset_in = get_client_quota_key(
        request, telegram_session_id=telegram_session_id
    )
    if is_owner or is_byok:
        return {
            "mode": "byok" if is_byok else "owner",
            "limit": None,
            "used": 0,
            "remaining": None,
            "reset_at_iso": reset_at_iso,
            "reset_in_seconds": reset_in,
            "owner_valid": is_owner,
        }

    limit = max(1, settings.default_daily_free_quota)
    now = datetime.now(timezone.utc)

    async with session_maker() as db:
        row = await db.get(DailyQuotaModel, quota_key)
        current_used = int(row.used_count) if row is not None else 0
        if current_used >= limit:
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "quota_exceeded",
                    "message": "سهمیه رایگان روزانه شما به پایان رسیده است.",
                    "limit": limit,
                    "used": current_used,
                    "remaining": 0,
                    "reset_at_iso": reset_at_iso,
                    "reset_in_seconds": reset_in,
                },
            )

        stmt = (
            sqlite_insert(DailyQuotaModel)
            .values(quota_key=quota_key, used_count=1, updated_at=now)
            .on_conflict_do_update(
                index_elements=["quota_key"],
                set_={
                    "used_count": DailyQuotaModel.used_count + 1,
                    "updated_at": now,
                },
            )
        )
        await db.execute(stmt)
        # Prune stale daily quota records older than 7 days
        cutoff = now - timedelta(days=7)
        await db.execute(
            delete(DailyQuotaModel)
            .where(DailyQuotaModel.updated_at < cutoff)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        db.expire_all()
        updated_row = await db.get(DailyQuotaModel, quota_key)
        new_used = int(updated_row.used_count) if updated_row is not None else current_used + 1

    return {
        "mode": "free",
        "limit": limit,
        "used": new_used,
        "remaining": max(0, limit - new_used),
        "reset_at_iso": reset_at_iso,
        "reset_in_seconds": reset_in,
        "owner_valid": False,
    }


def _fetch_gemini_models_sync(api_key: str) -> list[dict[str, Any]]:
    client = genai.Client(api_key=api_key)
    models_out: list[dict[str, Any]] = []
    for m in client.models.list():
        raw_name = getattr(m, "name", "") or ""
        short_id = raw_name.removeprefix("models/")
        if not short_id.startswith("gemini-"):
            continue
        lower_id = short_id.lower()
        if any(frag in lower_id for frag in _EXCLUDED_MODEL_FRAGMENTS):
            continue
        actions = getattr(m, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            continue
        models_out.append(
            {
                "id": short_id,
                "display_name": getattr(m, "display_name", None) or short_id,
                "description": (getattr(m, "description", None) or "")[:180],
                "input_token_limit": getattr(m, "input_token_limit", None),
                "output_token_limit": getattr(m, "output_token_limit", None),
            }
        )

    models_out.sort(key=lambda item: item["id"], reverse=True)
    return models_out


@router.get("/quota")
async def read_quota(
    request: Request,
    session_id: str | None = None,
    x_bot_secret: str | None = Header(default=None, alias="X-Bot-Secret"),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
) -> dict[str, Any]:
    """Return current server-side quota status and validate optional owner/BYOK state."""
    settings = request.app.state.settings
    telegram_session_id: str | None = None
    if session_id and session_id.startswith("tg_"):
        if not x_bot_secret or x_bot_secret != settings.bot_internal_secret:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: invalid X-Bot-Secret for tg_* session.",
            )
        telegram_session_id = session_id

    is_owner = bool(x_admin_key and settings.admin_api_key and x_admin_key == settings.admin_api_key)
    is_byok = bool(x_gemini_api_key and x_gemini_api_key.strip())
    return await get_quota_status(
        request.app.state.session_maker,
        request,
        settings,
        is_owner=is_owner,
        is_byok=is_byok,
        telegram_session_id=telegram_session_id,
    )


@router.get("/models")
async def list_gemini_models(
    request: Request,
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
) -> dict[str, Any]:
    """Dynamically fetch available Gemini generateContent models from Google GenAI API."""
    settings = request.app.state.settings
    user_key = (x_gemini_api_key or "").strip()
    active_key = user_key or (settings.gemini_api_key or "").strip()

    if not active_key:
        return {
            "source": "fallback",
            "default_model": settings.primary_llm_model,
            "models": [
                {
                    "id": settings.primary_llm_model,
                    "display_name": settings.primary_llm_model,
                    "description": "Default configured model",
                }
            ],
        }

    cache_key = (
        f"user:{hashlib.sha256(user_key.encode('utf-8')).hexdigest()}"
        if user_key
        else "server"
    )
    now_ts = time.time()
    cached = _model_cache.get(cache_key)
    if cached and (now_ts - cached[0]) < _MODEL_CACHE_TTL_SECONDS:
        return {
            "source": "gemini_live_cached",
            "default_model": settings.primary_llm_model,
            "models": cached[1],
        }

    try:
        models = await asyncio.to_thread(_fetch_gemini_models_sync, active_key)
    except Exception as exc:  # noqa: BLE001
        if user_key:
            raise HTTPException(
                status_code=401,
                detail="کلید Gemini واردشده معتبر نیست یا امکان دریافت لیست مدل‌ها وجود ندارد.",
            ) from exc
        return {
            "source": "fallback",
            "default_model": settings.primary_llm_model,
            "models": [
                {
                    "id": settings.primary_llm_model,
                    "display_name": settings.primary_llm_model,
                    "description": "Default configured model",
                }
            ],
        }

    if not models:
        models = [
            {
                "id": settings.primary_llm_model,
                "display_name": settings.primary_llm_model,
                "description": "Default configured model",
            }
        ]

    _model_cache[cache_key] = (now_ts, models)
    return {
        "source": "gemini_live",
        "default_model": settings.primary_llm_model,
        "models": models,
    }
