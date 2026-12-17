"""Admin endpoints protected by X-Admin-Key."""

import asyncio
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from scripts.run_sync import run_sync

router = APIRouter(prefix="/api/v1", tags=["admin"])


class SyncTriggerRequest(BaseModel):
    """Optional parameters for triggering incremental GitHub sync."""

    years: list[int] | None = None
    tiers: list[str] = Field(default_factory=lambda: ["text", "web"])
    limit: int | None = None


@router.post("/sync")
async def trigger_sync(
    request: Request,
    body: SyncTriggerRequest | None = None,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> dict[str, Any]:
    """Trigger incremental GitHub repository sync in the background."""
    settings = request.app.state.settings
    if not x_admin_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(status_code=403, detail="Invalid X-Admin-Key")

    payload = body or SyncTriggerRequest()
    tiers_set = {t.strip().lower() for t in payload.tiers if t.strip()} or {"text"}

    asyncio.create_task(
        run_sync(
            years=payload.years,
            tiers=tiers_set,
            limit=payload.limit,
            dry_run=False,
            verify_query=None,
            web_concurrency=settings.max_concurrent_extractions,
            reindex=False,
        )
    )
    return {"status": "started", "years": payload.years, "tiers": sorted(tiers_set)}
