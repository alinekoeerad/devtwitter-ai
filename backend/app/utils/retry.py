"""Async retry with exponential backoff + jitter + Gemini retryDelay parsing and daily API cost tracking."""

import asyncio
import random
import re
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

T = TypeVar("T")

_RETRY_DELAY_RE = re.compile(r"(?:retry in|retryDelay['\"]?:\s*['\"])(\d+(?:\.\d+)?)s", re.IGNORECASE)


class DailyBudgetExceededError(RuntimeError):
    """Raised when estimated daily API spend reaches the configured cap."""


class DailyCostTracker:
    """Tracks estimated USD spend for ingestion or chat within a run."""

    def __init__(self, max_cost_usd: float) -> None:
        self.max_cost_usd = max_cost_usd
        self.spent_usd = 0.0

    def record(self, amount_usd: float) -> None:
        """Add cost and raise if daily cap would be exceeded."""
        if self.spent_usd + amount_usd > self.max_cost_usd:
            raise DailyBudgetExceededError(
                f"Daily API budget cap (${self.max_cost_usd:.2f}) reached "
                f"(current=${self.spent_usd:.4f}, next=${amount_usd:.4f})."
            )
        self.spent_usd += amount_usd


def _is_retryable_exception(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate limit", "resource_exhausted", "503", "500", "unavailable"))


def _parse_retry_delay_seconds(exc: Exception) -> float | None:
    match = _RETRY_DELAY_RE.search(str(exc))
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


async def retry_async(
    coro_factory: Callable[[], Awaitable[T]],
    max_attempts: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 75.0,
) -> T:
    """Execute an async callable with exponential backoff + jitter and server retryDelay honoring."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await coro_factory()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt >= max_attempts or not _is_retryable_exception(exc):
                raise
            exp_delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
            jittered = random.uniform(0.3 * exp_delay, exp_delay)
            server_delay = _parse_retry_delay_seconds(exc)
            sleep_for = min(max_delay, max(jittered, (server_delay + 2.0) if server_delay else 0.0))
            if server_delay:
                print(f"[RateLimit] Waiting {sleep_for:.1f}s before retry {attempt}/{max_attempts}...", flush=True)
            await asyncio.sleep(sleep_for)
    assert last_exc is not None
    raise last_exc
