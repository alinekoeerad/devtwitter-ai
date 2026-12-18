"""aiogram v3 handlers for the DevTwitter AI Telegram bot."""

from __future__ import annotations

import asyncio
import html
import json
import logging
import time
from typing import Any

import httpx
from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.formatting import format_persian_int, markdown_to_telegram_html, render_stats_card
from app.config import get_settings
from app.rag.llm_client import validate_gemini_model_name
from app.utils.persian import normalize_persian_display

logger = logging.getLogger(__name__)
router = Router(name="devtwitter_bot")

# In-memory per-chat state (never persisted to SQLite or logged)
_chat_year_filters: dict[int, set[int]] = {}
_chat_suggested_questions: dict[int, list[str]] = {}
_chat_api_keys: dict[int, str] = {}
_chat_models: dict[int, str] = {}
_chat_awaiting_api_key: set[int] = set()
_chat_available_models: dict[int, list[dict[str, Any]]] = {}

_MODELS_PER_PAGE = 8
MAX_TELEGRAM_MSG_LEN = 4000
_STREAM_EDIT_INTERVAL_SEC = 0.85
_STREAM_PREVIEW_MAX_CHARS = 3800
_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

_DEFAULT_POPULAR_QUESTIONS: list[dict[str, Any]] = [
    {
        "query": "ابزارهای سبک برای مانیتورینگ کانتینرهای Docker در کانال چیست؟",
        "label": "ابزارهای سبک مانیتورینگ Docker",
        "count": 0,
    },
    {
        "query": "ابزارهای جایگزین Postman که در کانال معرفی شده چیست؟",
        "label": "ابزارهای جایگزین Postman در کانال",
        "count": 0,
    },
    {
        "query": "نکات مهم بهینه‌سازی Vite و ابزارهای بیلد جاوااسکریپت در کانال چیست؟",
        "label": "نکات بهینه‌سازی Vite و ابزارهای بیلد",
        "count": 0,
    },
]


def _to_persian_digits(value: int | str) -> str:
    return str(value).translate(_PERSIAN_DIGITS)


def _is_telegram_admin(user_id: int | None) -> bool:
    if user_id is None:
        return False
    settings = get_settings()
    allowed_ids = {
        int(x.strip())
        for x in (settings.telegram_admin_ids or "").split(",")
        if x.strip().isdigit()
    }
    return user_id in allowed_ids


def _mask_api_key(key: str) -> str:
    cleaned = key.strip()
    if len(cleaned) < 10:
        return "***"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def _format_reset_seconds_fa(seconds: int | None) -> str:
    if seconds is None or seconds <= 0:
        return "به زودی"
    total_mins = max(1, seconds // 60)
    hours, mins = divmod(total_mins, 60)
    if hours > 0 and mins > 0:
        return f"{_to_persian_digits(hours)} ساعت و {_to_persian_digits(mins)} دقیقه"
    if hours > 0:
        return f"{_to_persian_digits(hours)} ساعت"
    return f"{_to_persian_digits(mins)} دقیقه"


def _build_chat_headers(chat_id: int, user_id: int | None = None) -> dict[str, str]:
    settings = get_settings()
    headers: dict[str, str] = {}
    if settings.bot_internal_secret:
        headers["X-Bot-Secret"] = settings.bot_internal_secret
    api_key = _chat_api_keys.get(chat_id)
    if api_key:
        headers["X-Gemini-Api-Key"] = api_key
    elif _is_telegram_admin(user_id) and settings.admin_api_key:
        headers["X-Admin-Key"] = settings.admin_api_key
    model = _chat_models.get(chat_id)
    if model:
        headers["X-Gemini-Model"] = model
    return headers


def _format_years_summary(years: set[int]) -> str:
    """Format selected years concisely (e.g. '۲۰۲۳ تا ۲۰۲۵' or '۲۰۲۵، ۲۰۲۱')."""
    if not years:
        return "همه سال‌ها"
    sorted_asc = sorted(years)
    if len(sorted_asc) == 1:
        return _to_persian_digits(sorted_asc[0])
    is_consecutive = all(
        sorted_asc[i] == sorted_asc[i - 1] + 1 for i in range(1, len(sorted_asc))
    )
    if is_consecutive:
        return f"{_to_persian_digits(sorted_asc[0])} تا {_to_persian_digits(sorted_asc[-1])}"
    return "، ".join(_to_persian_digits(y) for y in reversed(sorted_asc))


def _split_message(text: str, limit: int = MAX_TELEGRAM_MSG_LEN) -> list[str]:
    """Split a long response into Telegram-safe chunks at newline or space boundaries."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _build_sources_keyboard(sources: list[dict]) -> InlineKeyboardMarkup:
    """Build a 2-column compact keyboard for cited posts plus quick chat actions."""
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    seen_ids: set[int] = set()

    for src in sources:
        msg_id = src.get("message_id")
        url = src.get("telegram_url")
        if not msg_id or not url or int(msg_id) in seen_ids:
            continue
        pid = int(msg_id)
        seen_ids.add(pid)
        year = src.get("year")
        label = f"📌 #{pid} · {_to_persian_digits(year)}" if year else f"📌 #{pid}"
        current_row.append(InlineKeyboardButton(text=label, url=str(url)))
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []
        if len(seen_ids) >= 6:
            break

    if current_row:
        rows.append(current_row)

    rows.append(
        [
            InlineKeyboardButton(text="🔄 گفتگوی جدید", callback_data="action:new"),
            InlineKeyboardButton(text="📅 فیلتر سال", callback_data="menu:year"),
            InlineKeyboardButton(text="🔑 API/مدل", callback_data="menu:api"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_start_keyboard(popular: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    """Build clean symmetrical welcome keyboard: 3 full-width popular questions + 2x2 utility rows."""
    rows: list[list[InlineKeyboardButton]] = []
    for idx, item in enumerate(popular[:3]):
        label = str(item.get("label") or item.get("query") or "")[:44]
        rows.append([InlineKeyboardButton(text=f"🔥 {label}", callback_data=f"pq:{idx}")])

    rows.append(
        [
            InlineKeyboardButton(text="📅 فیلتر سال", callback_data="menu:year"),
            InlineKeyboardButton(text="📊 آمار آرشیو", callback_data="menu:stats"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="🔑 کلید API و مدل", callback_data="menu:api"),
            InlineKeyboardButton(text="🤖 انتخاب مدل", callback_data="menu:model"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="🔄 گفتگوی جدید", callback_data="action:new"),
            InlineKeyboardButton(text="📢 کانال @DevTwitter", url="https://t.me/DevTwitter"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_api_keyboard(has_key: bool) -> InlineKeyboardMarkup:
    """Build inline keyboard for BYOK Gemini API key and model settings."""
    row1 = [
        InlineKeyboardButton(
            text="🔑 تغییر کلید شخصی" if has_key else "🔑 ثبت کلید شخصی",
            callback_data="api:set",
        )
    ]
    if has_key:
        row1.append(InlineKeyboardButton(text="🗑️ حذف کلید", callback_data="api:clear"))
    return InlineKeyboardMarkup(
        inline_keyboard=[
            row1,
            [InlineKeyboardButton(text="🤖 انتخاب مدل هوش مصنوعی", callback_data="menu:model")],
            [
                InlineKeyboardButton(
                    text="🔗 دریافت کلید از AI Studio",
                    url="https://aistudio.google.com/apikey",
                )
            ],
        ]
    )


def _build_model_keyboard(
    models: list[dict[str, Any]],
    active_model: str | None,
    default_model: str,
    page: int = 0,
) -> InlineKeyboardMarkup:
    """Build paginated inline keyboard for dynamic Gemini model selection."""
    default_label = (
        f"✅ پیش‌فرض سرور ({default_model})"
        if not active_model
        else f"پیش‌فرض سرور ({default_model})"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=default_label[:60], callback_data="model:default")]
    ]

    total = len(models)
    total_pages = max(1, (total + _MODELS_PER_PAGE - 1) // _MODELS_PER_PAGE)
    safe_page = max(0, min(page, total_pages - 1))
    start = safe_page * _MODELS_PER_PAGE
    end = min(start + _MODELS_PER_PAGE, total)

    for global_idx in range(start, end):
        m = models[global_idx]
        mid = str(m.get("id") or "")
        if not mid:
            continue
        display = str(m.get("display_name") or mid)
        label_base = mid if display == mid else f"{mid} ({display})"
        prefix = "✅ " if active_model == mid else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{prefix}{label_base}"[:60],
                    callback_data=f"model:pick:{global_idx}",
                )
            ]
        )

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if safe_page > 0:
            nav_row.append(
                InlineKeyboardButton(text="◀️ قبلی", callback_data=f"model:page:{safe_page - 1}")
            )
        if safe_page < total_pages - 1:
            nav_row.append(
                InlineKeyboardButton(text="▶️ بعدی", callback_data=f"model:page:{safe_page + 1}")
            )
        if nav_row:
            rows.append(nav_row)

    rows.append([InlineKeyboardButton(text="🔑 تنظیمات کلید API", callback_data="menu:api")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_year_keyboard(years: list[int], active_years: set[int]) -> InlineKeyboardMarkup:
    """Build dynamic 3-column multi-select year filter inline keyboard with Persian digits."""
    all_label = "✅ همه سال‌ها" if not active_years else "همه سال‌ها"
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=all_label, callback_data="year:all")]
    ]
    row: list[InlineKeyboardButton] = []
    for yr in sorted(years, reverse=True):
        yr_fa = _to_persian_digits(yr)
        label = f"✅ {yr_fa}" if yr in active_years else yr_fa
        row.append(InlineKeyboardButton(text=label, callback_data=f"year:{yr}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _fetch_stats() -> dict[str, Any] | None:
    """Fetch archive stats from the FastAPI backend."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/stats"
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch /api/v1/stats: %s", exc)
        return None


async def _fetch_popular_questions(limit: int = 3) -> list[dict[str, Any]]:
    """Fetch top-N most asked questions dynamically from the FastAPI backend."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/popular-questions"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params={"limit": limit})
            resp.raise_for_status()
            items = resp.json().get("questions") or []
            if items:
                return items[:limit]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch /api/v1/popular-questions: %s", exc)
    return _DEFAULT_POPULAR_QUESTIONS[:limit]


async def _fetch_quota(chat_id: int, user_id: int | None = None) -> dict[str, Any] | None:
    """Fetch per-chat quota status from the FastAPI backend."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/quota"
    headers = _build_chat_headers(chat_id, user_id)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params={"session_id": f"tg_{chat_id}"}, headers=headers)
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch /api/v1/quota: %s", exc)
        return None


async def _fetch_models(api_key: str | None = None) -> tuple[list[dict[str, Any]], str, int]:
    """Fetch live Gemini models from /api/v1/models; returns (models, default_model, status_code)."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/models"
    headers: dict[str, str] = {}
    if api_key:
        headers["X-Gemini-Api-Key"] = api_key
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 401:
                return [], settings.primary_llm_model, 401
            resp.raise_for_status()
            data = resp.json()
            return (
                list(data.get("models") or []),
                str(data.get("default_model") or settings.primary_llm_model),
                resp.status_code,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch /api/v1/models: %s", exc)
        return [], settings.primary_llm_model, 500


async def _reset_backend_session(chat_id: int) -> bool:
    """Clear server-side chat history for tg_<chat_id>."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/sessions/tg_{chat_id}"
    headers: dict[str, str] = {}
    if settings.bot_internal_secret:
        headers["X-Bot-Secret"] = settings.bot_internal_secret
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.delete(url, headers=headers)
            resp.raise_for_status()
            return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to delete session tg_%s: %s", chat_id, exc)
        return False


async def _safe_send_html(
    bot: Bot,
    chat_id: int,
    html_text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    """Send Telegram HTML message with plain-text fallback on malformed markup."""
    try:
        return await bot.send_message(
            chat_id=chat_id,
            text=html_text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except TelegramBadRequest as exc:
        logger.warning("Telegram HTML send failed (%s); falling back to plain text.", exc)
        return await bot.send_message(
            chat_id=chat_id,
            text=html_text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )


async def _safe_edit_html(
    msg: Message,
    html_text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Edit Telegram HTML message safely, ignoring unchanged content."""
    try:
        await msg.edit_text(
            text=html_text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return
        logger.warning("Telegram HTML edit failed (%s); falling back to plain text.", exc)
        try:
            await msg.edit_text(
                text=html_text,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        except TelegramBadRequest:
            pass


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    """Rich welcome card with @DevTwitter attribution and dynamic top-3 popular questions."""
    _chat_awaiting_api_key.discard(message.chat.id)
    stats, popular = await asyncio.gather(
        _fetch_stats(),
        _fetch_popular_questions(limit=3),
    )
    _chat_suggested_questions[message.chat.id] = [str(item["query"]) for item in popular]

    total_posts = int(stats.get("total_posts", 0) or 0) if stats else 0
    archive_line = (
        f"📚 آرشیو فعال: <b>{format_persian_int(total_posts)} پست</b> از کانال @DevTwitter\n"
        if total_posts > 0
        else ""
    )
    text = (
        "سلام! 👋 به دستیار هوشمند <b>DevTwitter AI</b> خوش آمدید.\n\n"
        f"{archive_line}"
        "<blockquote>من پرسش‌های برنامه‌نویسی و فنی شما را بر پایهٔ آرشیو کانال "
        "<b>@DevTwitter</b> جستجو می‌کنم و پاسخ‌ها را با استناد مستقیم به پست‌های اصلی ارائه می‌دهم.</blockquote>\n\n"
        "🔥 <b>پرتکرارترین پرسش‌های کاربران</b> (یا سؤال خودتان را بنویسید):"
    )
    await _safe_send_html(
        message.bot,
        message.chat.id,
        text,
        reply_markup=_build_start_keyboard(popular),
    )


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    """Attribution and architecture notice."""
    _chat_awaiting_api_key.discard(message.chat.id)
    text = (
        "ℹ️ <b>درباره DevTwitter AI</b>\n\n"
        "<blockquote>این دستیار بر پایهٔ آرشیو عمومی کانال تلگرام <b>@DevTwitter</b> "
        "(<code>https://github.com/DevTwitter/devtwitter-data</code>) ساخته شده است.</blockquote>\n\n"
        "• جستجوی هیبریدی دوزبانه (<code>multilingual-e5-large</code> + <code>BM25</code>)\n"
        "• استناد دقیق به شمارهٔ پست‌های اصلی و آگاهی از سال انتشار\n"
        "• گارد ضدتوهم و امتناع صادقانه در صورت نبود پاسخ در آرشیو"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📢 کانال @DevTwitter", url="https://t.me/DevTwitter")]]
    )
    await _safe_send_html(message.bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """List available bot commands."""
    _chat_awaiting_api_key.discard(message.chat.id)
    text = (
        "📖 <b>راهنمای دستورات DevTwitter AI</b>\n\n"
        "• /new — شروع گفتگوی جدید و پاک‌سازی حافظهٔ چت\n"
        "• /year — منوی شیشه‌ای فیلتر جستجو بر اساس سال\n"
        "• <code>/year 2024</code> یا <code>/year all</code> — تنظیم سریع فیلتر سال\n"
        "• /api — وضعیت سهمیه روزانه و تنظیم کلید شخصی Gemini (نامحدود)\n"
        "• /model — انتخاب مدل هوش مصنوعی Gemini از لیست زنده\n"
        "• /stats — آمار کامل آرشیو و تفکیک سال‌ها\n"
        "• /about — معرفی منبع و کانال @DevTwitter\n"
        "• /sync — همگام‌سازی جدید آرشیو (مخصوص ادمین)\n\n"
        "💬 برای پرسش و پاسخ، پیام فارسی یا انگلیسی خود را مستقیماً ارسال کنید."
    )
    await _safe_send_html(message.bot, message.chat.id, text)


@router.message(Command("new"))
async def cmd_new(message: Message) -> None:
    """Reset the server-side conversation history for this Telegram chat."""
    _chat_awaiting_api_key.discard(message.chat.id)
    ok = await _reset_backend_session(message.chat.id)
    if ok:
        await _safe_send_html(
            message.bot,
            message.chat.id,
            "🔄 <b>گفتگوی جدید شروع شد.</b>\nحافظهٔ مکالمهٔ قبلی پاک شد؛ سؤال جدیدتان را بپرسید.",
        )
    else:
        await _safe_send_html(
            message.bot,
            message.chat.id,
            "⚠️ خطا در پاک‌سازی گفتگو روی سرور. لطفاً لحظاتی بعد دوباره تلاش کنید.",
        )


@router.message(Command("year"))
async def cmd_year(message: Message) -> None:
    """Set/clear multi-year filter directly or display dynamic inline multi-select year menu."""
    _chat_awaiting_api_key.discard(message.chat.id)
    raw = (message.text or "").split(maxsplit=1)
    if len(raw) >= 2:
        arg = normalize_persian_display(raw[1].strip().lower())
        if arg in {"all", "همه", "clear", "reset"}:
            _chat_year_filters.pop(message.chat.id, None)
            await _safe_send_html(
                message.bot,
                message.chat.id,
                "✅ فیلتر سال حذف شد؛ جستجو روی <b>همه سال‌ها</b> انجام می‌شود.",
            )
            return

        tokens = [t.strip() for t in arg.replace("،", " ").replace(",", " ").split() if t.strip()]
        parsed_years = {int(t) for t in tokens if t.isdigit() and 2015 <= int(t) <= 2100}
        if parsed_years and len(parsed_years) == len(tokens):
            _chat_year_filters[message.chat.id] = parsed_years
            summary = _format_years_summary(parsed_years)
            await _safe_send_html(
                message.bot,
                message.chat.id,
                f"✅ فیلتر سال روی <b>{summary}</b> تنظیم شد.",
            )
            return

        await _safe_send_html(
            message.bot,
            message.chat.id,
            "⚠️ فرمت سال معتبر نیست. مثال: <code>/year 2024 2025</code> یا <code>/year all</code>",
        )
        return

    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    active_years = _chat_year_filters.get(message.chat.id, set())
    summary = _format_years_summary(active_years)
    await _safe_send_html(
        message.bot,
        message.chat.id,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: <b>{summary}</b>\n\nروی هر سال بزنید تا اضافه یا حذف شود:",
        reply_markup=_build_year_keyboard(years, active_years),
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    """Fetch archive stats from the FastAPI backend and display visual HTML card."""
    _chat_awaiting_api_key.discard(message.chat.id)
    data = await _fetch_stats()
    if data is None:
        await _safe_send_html(message.bot, message.chat.id, "❌ خطا در دریافت آمار از سرور بک‌اند.")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📅 فیلتر بر اساس سال", callback_data="menu:year")]]
    )
    await _safe_send_html(message.bot, message.chat.id, render_stats_card(data), reply_markup=kb)


@router.message(Command("sync"))
async def cmd_sync(message: Message) -> None:
    """Trigger incremental sync on the backend (requires TELEGRAM_ADMIN_IDS + ADMIN_API_KEY)."""
    _chat_awaiting_api_key.discard(message.chat.id)
    settings = get_settings()
    user_id = message.from_user.id if message.from_user else None
    if not _is_telegram_admin(user_id):
        await _safe_send_html(
            message.bot, message.chat.id, "⛔ این دستور فقط برای ادمین‌های مجاز ربات فعال است."
        )
        return

    if not settings.admin_api_key:
        await _safe_send_html(
            message.bot,
            message.chat.id,
            "⚠️ کلید ادمین (<code>ADMIN_API_KEY</code>) در سرور تنظیم نشده است.",
        )
        return

    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/sync"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers={"X-Admin-Key": settings.admin_api_key})
            if resp.status_code in {401, 403}:
                await _safe_send_html(message.bot, message.chat.id, "⛔ عدم دسترسی ادمین برای همگام‌سازی.")
                return
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to trigger /api/v1/sync: %s", exc)
        await _safe_send_html(
            message.bot, message.chat.id, "❌ خطا در ارسال درخواست همگام‌سازی به بک‌اند."
        )
        return

    status = html.escape(str(data.get("status", "started")))
    await _safe_send_html(
        message.bot, message.chat.id, f"🔄 وضعیت همگام‌سازی: <code>{status}</code>"
    )


def _render_api_status_text(chat_id: int, quota: dict[str, Any] | None) -> str:
    """Render concise HTML status card for personal Gemini API key, model, and quota."""
    settings = get_settings()
    active_key = _chat_api_keys.get(chat_id)
    active_model = _chat_models.get(chat_id) or settings.primary_llm_model
    model_source = "انتخابی" if chat_id in _chat_models else "پیش‌فرض سرور"

    mode = quota.get("mode") if quota else None
    if active_key or mode == "byok":
        key_label = _mask_api_key(active_key) if active_key else "فعال"
        status_line = f"🟢 <b>وضعیت:</b> کلید شخصی فعال (نامحدود) · <code>{html.escape(key_label)}</code>"
    elif mode == "owner":
        status_line = "🟢 <b>وضعیت:</b> دسترسی نامحدود ادمین (Owner)"
    elif quota and quota.get("limit") is not None:
        limit = int(quota["limit"])
        remaining = int(quota.get("remaining") or 0)
        reset_fa = _format_reset_seconds_fa(quota.get("reset_in_seconds"))
        if remaining == 0:
            status_line = (
                f"🔴 <b>وضعیت:</b> سهمیه رایگان روزانه تمام شد (۰ از {_to_persian_digits(limit)})\n"
                f"⏳ <b>بازنشانی:</b> {reset_fa}"
            )
        else:
            status_line = (
                f"🟡 <b>وضعیت:</b> سهمیه رایگان سرور "
                f"({_to_persian_digits(remaining)} از {_to_persian_digits(limit)} سوال باقی‌مانده)\n"
                f"⏳ <b>بازنشانی:</b> {reset_fa}"
            )
    else:
        status_line = "🟡 <b>وضعیت:</b> سهمیه رایگان سرور"

    return (
        "🔑 <b>تنظیمات کلید Gemini API و سهمیه</b>\n\n"
        f"{status_line}\n"
        f"🤖 <b>مدل فعال:</b> <code>{html.escape(active_model)}</code> ({model_source})\n\n"
        "<blockquote>کلید شخصی شما فقط به‌صورت موقت در حافظهٔ رم نگهداری می‌شود، هرگز در دیتابیس یا لاگ ذخیره نمی‌گردد "
        "و پیام حاوی کلید بلافاصله از چت حذف می‌شود.</blockquote>"
    )


async def _validate_and_store_api_key(chat_id: int, raw_key: str) -> tuple[bool, str]:
    """Validate a user Gemini API key via /api/v1/models and store it in RAM on success."""
    key = raw_key.strip()
    if not key:
        return False, "⚠️ کلید واردشده خالی است."

    models, _, status_code = await _fetch_models(api_key=key)
    if status_code == 401 or not models:
        return False, "❌ کلید Gemini واردشده معتبر نیست یا امکان دریافت لیست مدل‌ها وجود ندارد."

    _chat_api_keys[chat_id] = key
    _chat_available_models[chat_id] = models
    _chat_awaiting_api_key.discard(chat_id)

    active_model = _chat_models.get(chat_id)
    valid_ids = {str(m.get("id") or "") for m in models}
    if active_model and active_model not in valid_ids:
        _chat_models.pop(chat_id, None)

    return True, f"✅ کلید شخصی با موفقیت اعتبارسنجی و فعال شد ({_to_persian_digits(len(models))} مدل در دسترس)."


@router.message(Command("api"))
async def cmd_api(message: Message) -> None:
    """Manage personal BYOK Gemini API key and view per-chat quota status."""
    chat_id = message.chat.id
    user_id = message.from_user.id if message.from_user else None
    _chat_awaiting_api_key.discard(chat_id)

    raw = (message.text or "").split(maxsplit=1)
    if len(raw) >= 2:
        arg = raw[1].strip()
        if arg.lower() in {"clear", "delete", "remove", "reset"} or arg == "حذف":
            _chat_api_keys.pop(chat_id, None)
            quota = await _fetch_quota(chat_id, user_id)
            await _safe_send_html(
                message.bot,
                chat_id,
                "🗑️ کلید شخصی حذف شد؛ درخواست‌ها از سهمیهٔ رایگان سرور استفاده می‌کنند.\n\n"
                + _render_api_status_text(chat_id, quota),
                reply_markup=_build_api_keyboard(False),
            )
            return

        # Delete user message containing raw API key immediately
        try:
            await message.delete()
        except TelegramBadRequest:
            pass

        ok, msg_text = await _validate_and_store_api_key(chat_id, arg)
        if not ok:
            await _safe_send_html(
                message.bot,
                chat_id,
                msg_text,
                reply_markup=_build_api_keyboard(chat_id in _chat_api_keys),
            )
            return

        quota = await _fetch_quota(chat_id, user_id)
        await _safe_send_html(
            message.bot,
            chat_id,
            f"{msg_text}\n\n" + _render_api_status_text(chat_id, quota),
            reply_markup=_build_api_keyboard(True),
        )
        return

    quota = await _fetch_quota(chat_id, user_id)
    await _safe_send_html(
        message.bot,
        chat_id,
        _render_api_status_text(chat_id, quota),
        reply_markup=_build_api_keyboard(chat_id in _chat_api_keys),
    )


@router.message(Command("model"))
async def cmd_model(message: Message) -> None:
    """Select active Gemini model from live /api/v1/models or via /model <model_id>."""
    chat_id = message.chat.id
    _chat_awaiting_api_key.discard(chat_id)
    settings = get_settings()

    raw = (message.text or "").split(maxsplit=1)
    if len(raw) >= 2:
        arg = raw[1].strip()
        if arg.lower() in {"default", "reset", "clear"} or arg in {"پیش‌فرض", "پيش‌فرض"}:
            _chat_models.pop(chat_id, None)
            await _safe_send_html(
                message.bot,
                chat_id,
                f"✅ مدل روی پیش‌فرض سرور (<code>{html.escape(settings.primary_llm_model)}</code>) تنظیم شد.",
            )
            return
        try:
            validated = validate_gemini_model_name(arg)
        except ValueError as exc:
            await _safe_send_html(
                message.bot,
                chat_id,
                f"⚠️ نام مدل نامعتبر است: <code>{html.escape(str(exc))}</code>",
            )
            return
        if validated:
            _chat_models[chat_id] = validated
            await _safe_send_html(
                message.bot,
                chat_id,
                f"✅ مدل فعال روی <code>{html.escape(validated)}</code> تنظیم شد.",
            )
            return

    models, default_model, _ = await _fetch_models(_chat_api_keys.get(chat_id))
    _chat_available_models[chat_id] = models
    active_model = _chat_models.get(chat_id)
    active_label = active_model or f"{default_model} (پیش‌فرض سرور)"
    await _safe_send_html(
        message.bot,
        chat_id,
        f"🤖 <b>انتخاب مدل هوش مصنوعی Gemini</b>\nمدل فعلی: <code>{html.escape(active_label)}</code>\n\nیکی از مدل‌های زیر را انتخاب کنید:",
        reply_markup=_build_model_keyboard(models, active_model, default_model, page=0),
    )


@router.callback_query(F.data == "menu:api")
async def cb_menu_api(callback: CallbackQuery) -> None:
    """Show BYOK API key & quota dashboard."""
    await callback.answer()
    if callback.message is None:
        return
    chat_id = callback.message.chat.id
    user_id = callback.from_user.id if callback.from_user else None
    _chat_awaiting_api_key.discard(chat_id)
    quota = await _fetch_quota(chat_id, user_id)
    await _safe_send_html(
        callback.bot,
        chat_id,
        _render_api_status_text(chat_id, quota),
        reply_markup=_build_api_keyboard(chat_id in _chat_api_keys),
    )


@router.callback_query(F.data == "api:set")
async def cb_api_set(callback: CallbackQuery) -> None:
    """Prompt user to send their personal Gemini API key."""
    await callback.answer()
    if callback.message is None:
        return
    chat_id = callback.message.chat.id
    _chat_awaiting_api_key.add(chat_id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ انصراف", callback_data="api:cancel")]]
    )
    await _safe_send_html(
        callback.bot,
        chat_id,
        "🔑 لطفاً کلید <b>Gemini API</b> خود را ارسال کنید (مثلاً <code>AIzaSy...</code>):\n\n"
        "<i>پیام شما بلافاصله پس از دریافت از چت حذف می‌شود و کلید فقط در حافظهٔ رم نگهداری خواهد شد.</i>",
        reply_markup=kb,
    )


@router.callback_query(F.data == "api:cancel")
async def cb_api_cancel(callback: CallbackQuery) -> None:
    """Cancel waiting for personal API key input."""
    if callback.message is None:
        await callback.answer()
        return
    _chat_awaiting_api_key.discard(callback.message.chat.id)
    await callback.answer("لغو شد")
    await _safe_edit_html(callback.message, "❌ ثبت کلید شخصی لغو شد.")


@router.callback_query(F.data == "api:clear")
async def cb_api_clear(callback: CallbackQuery) -> None:
    """Clear personal BYOK Gemini API key for this chat."""
    if callback.message is None:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    user_id = callback.from_user.id if callback.from_user else None
    _chat_api_keys.pop(chat_id, None)
    _chat_awaiting_api_key.discard(chat_id)
    quota = await _fetch_quota(chat_id, user_id)
    await callback.answer("کلید شخصی حذف شد")
    await _safe_edit_html(
        callback.message,
        _render_api_status_text(chat_id, quota),
        reply_markup=_build_api_keyboard(False),
    )


@router.callback_query(F.data == "menu:model")
async def cb_menu_model(callback: CallbackQuery) -> None:
    """Show paginated Gemini model selector."""
    await callback.answer()
    if callback.message is None:
        return
    chat_id = callback.message.chat.id
    _chat_awaiting_api_key.discard(chat_id)
    models, default_model, _ = await _fetch_models(_chat_api_keys.get(chat_id))
    _chat_available_models[chat_id] = models
    active_model = _chat_models.get(chat_id)
    active_label = active_model or f"{default_model} (پیش‌فرض سرور)"
    await _safe_send_html(
        callback.bot,
        chat_id,
        f"🤖 <b>انتخاب مدل هوش مصنوعی Gemini</b>\nمدل فعلی: <code>{html.escape(active_label)}</code>\n\nیکی از مدل‌های زیر را انتخاب کنید:",
        reply_markup=_build_model_keyboard(models, active_model, default_model, page=0),
    )


@router.callback_query(F.data.startswith("model:"))
async def cb_select_model(callback: CallbackQuery) -> None:
    """Handle model selection, reset to server default, or pagination."""
    if callback.message is None or callback.data is None:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    settings = get_settings()
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    models = _chat_available_models.get(chat_id)
    default_model = settings.primary_llm_model
    if models is None:
        models, default_model, _ = await _fetch_models(_chat_api_keys.get(chat_id))
        _chat_available_models[chat_id] = models

    page = 0
    if action == "default":
        _chat_models.pop(chat_id, None)
        await callback.answer(f"مدل پیش‌فرض ({default_model}) انتخاب شد")
    elif action == "pick" and len(parts) == 3 and parts[2].isdigit():
        idx = int(parts[2])
        if idx < 0 or idx >= len(models):
            await callback.answer("لیست مدل‌ها منقضی شده؛ دوباره باز کنید.")
            return
        chosen = str(models[idx].get("id") or "")
        _chat_models[chat_id] = chosen
        page = idx // _MODELS_PER_PAGE
        await callback.answer(f"مدل {chosen} فعال شد")
    elif action == "page" and len(parts) == 3 and parts[2].isdigit():
        page = int(parts[2])
        await callback.answer()
    else:
        await callback.answer("گزینه نامعتبر")
        return

    active_model = _chat_models.get(chat_id)
    active_label = active_model or f"{default_model} (پیش‌فرض سرور)"
    await _safe_edit_html(
        callback.message,
        f"🤖 <b>انتخاب مدل هوش مصنوعی Gemini</b>\nمدل فعلی: <code>{html.escape(active_label)}</code>\n\nیکی از مدل‌های زیر را انتخاب کنید:",
        reply_markup=_build_model_keyboard(models, active_model, default_model, page=page),
    )


@router.callback_query(F.data == "menu:year")
async def cb_menu_year(callback: CallbackQuery) -> None:
    """Show dynamic multi-select year filter keyboard."""
    await callback.answer()
    if callback.message is None:
        return
    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    active_years = _chat_year_filters.get(callback.message.chat.id, set())
    summary = _format_years_summary(active_years)
    await _safe_send_html(
        callback.bot,
        callback.message.chat.id,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: <b>{summary}</b>\n\nروی هر سال بزنید تا اضافه یا حذف شود:",
        reply_markup=_build_year_keyboard(years, active_years),
    )


@router.callback_query(F.data.startswith("year:"))
async def cb_select_year(callback: CallbackQuery) -> None:
    """Toggle a year in multi-select filter and edit inline keyboard in place."""
    if callback.message is None or callback.data is None:
        await callback.answer()
        return

    chat_id = callback.message.chat.id
    val = callback.data.split(":", 1)[1]
    if val == "all":
        _chat_year_filters.pop(chat_id, None)
        active_years: set[int] = set()
    elif val.isdigit():
        yr = int(val)
        current = set(_chat_year_filters.get(chat_id, set()))
        if yr in current:
            current.remove(yr)
        else:
            current.add(yr)
        if current:
            _chat_year_filters[chat_id] = current
        else:
            _chat_year_filters.pop(chat_id, None)
        active_years = current
    else:
        await callback.answer("مقدار نامعتبر")
        return

    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    for yr in active_years:
        if yr not in years:
            years.append(yr)
    summary = _format_years_summary(active_years)
    await _safe_edit_html(
        callback.message,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: <b>{summary}</b>\n\nروی هر سال بزنید تا اضافه یا حذف شود:",
        reply_markup=_build_year_keyboard(years, active_years),
    )
    await callback.answer(f"فیلتر: {summary}")


@router.callback_query(F.data == "menu:stats")
async def cb_menu_stats(callback: CallbackQuery) -> None:
    """Show archive stats card from welcome button."""
    await callback.answer()
    if callback.message is None:
        return
    data = await _fetch_stats()
    if data is None:
        await _safe_send_html(
            callback.bot, callback.message.chat.id, "❌ خطا در دریافت آمار از سرور بک‌اند."
        )
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📅 فیلتر بر اساس سال", callback_data="menu:year")]]
    )
    await _safe_send_html(
        callback.bot, callback.message.chat.id, render_stats_card(data), reply_markup=kb
    )


@router.callback_query(F.data == "action:new")
async def cb_action_new(callback: CallbackQuery) -> None:
    """Reset session history from inline action button."""
    if callback.message is None:
        await callback.answer()
        return
    ok = await _reset_backend_session(callback.message.chat.id)
    if ok:
        await callback.answer("گفتگوی جدید شروع شد")
        await _safe_send_html(
            callback.bot,
            callback.message.chat.id,
            "🔄 <b>گفتگوی جدید شروع شد.</b>\nحافظهٔ مکالمهٔ قبلی پاک شد؛ سؤال جدیدتان را بپرسید.",
        )
    else:
        await callback.answer("خطا در پاک‌سازی گفتگو", show_alert=True)


@router.callback_query(F.data.startswith("pq:"))
async def cb_popular_question(callback: CallbackQuery) -> None:
    """Run one of the dynamic top-3 popular questions."""
    if callback.message is None or callback.data is None:
        await callback.answer()
        return
    idx_str = callback.data.split(":", 1)[1]
    if not idx_str.isdigit():
        await callback.answer("پرسش یافت نشد")
        return
    idx = int(idx_str)

    chat_id = callback.message.chat.id
    cached = _chat_suggested_questions.get(chat_id)
    if not cached:
        popular = await _fetch_popular_questions(limit=3)
        cached = [str(item["query"]) for item in popular]
        _chat_suggested_questions[chat_id] = cached

    if idx < 0 or idx >= len(cached):
        await callback.answer("پرسش یافت نشد")
        return

    question = cached[idx]
    await callback.answer("در حال پرسش...")
    await _safe_send_html(
        callback.bot,
        chat_id,
        f"💬 <b>پرسش انتخاب‌شده:</b>\n<i>{html.escape(question)}</i>",
    )
    user_id = callback.from_user.id if callback.from_user else None
    await _stream_answer(callback.bot, chat_id, question, user_id=user_id)


async def _stream_answer(
    bot: Bot, chat_id: int, query: str, *, user_id: int | None = None
) -> None:
    """Stream RAG answer via SSE and progressively update Telegram message with HTML + sources."""
    t0 = time.perf_counter()
    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    status_msg = await _safe_send_html(
        bot, chat_id, "🔎 <i>در حال جستجو در آرشیو و نگارش پاسخ...</i>"
    )

    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/chat/stream"
    active_years = _chat_year_filters.get(chat_id, set())
    payload: dict[str, Any] = {
        "query": query,
        "session_id": f"tg_{chat_id}",
    }
    if active_years:
        payload["filters"] = {"years": sorted(active_years)}

    headers = _build_chat_headers(chat_id, user_id)

    raw_text = ""
    sources: list[dict[str, Any]] = []
    stream_error: str | None = None
    last_edit_ts = 0.0
    last_preview = ""

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code == 429:
                    raw_body = await resp.aread()
                    detail: dict[str, Any] = {}
                    try:
                        parsed = json.loads(raw_body.decode("utf-8", errors="ignore"))
                        if isinstance(parsed.get("detail"), dict):
                            detail = parsed["detail"]
                    except json.JSONDecodeError:
                        pass

                    if detail.get("code") == "quota_exceeded":
                        limit = int(detail.get("limit") or settings.default_daily_free_quota)
                        reset_fa = _format_reset_seconds_fa(detail.get("reset_in_seconds"))
                        kb = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="🔑 تنظیم کلید شخصی (نامحدود)",
                                        callback_data="menu:api",
                                    )
                                ]
                            ]
                        )
                        await _safe_edit_html(
                            status_msg,
                            f"⏳ <b>سهمیه رایگان روزانه شما ({_to_persian_digits(limit)} پرسش) به پایان رسیده است.</b>\n"
                            f"زمان بازنشانی: <b>{reset_fa}</b>\n\n"
                            "برای ادامهٔ نامحدود می‌توانید کلید شخصی Gemini خود را در ربات تنظیم کنید:",
                            reply_markup=kb,
                        )
                        return

                    await _safe_edit_html(
                        status_msg,
                        "⏳ تعداد درخواست‌ها زیاد است. لطفاً کمی صبر کنید و دوباره امتحان کنید.",
                    )
                    return

                if resp.status_code in {400, 401, 403}:
                    kb = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [InlineKeyboardButton(text="🔑 بررسی تنظیمات API/مدل", callback_data="menu:api")]
                        ]
                    )
                    await _safe_edit_html(
                        status_msg,
                        "⚠️ خطا در اعتبار کلید API یا مدل انتخاب‌شده. لطفاً تنظیمات خود را بررسی کنید.",
                        reply_markup=kb,
                    )
                    return

                resp.raise_for_status()

                event_name: str | None = None
                async for line in resp.aiter_lines():
                    if not line:
                        event_name = None
                        continue
                    if line.startswith("event:"):
                        event_name = line[6:].strip()
                        continue
                    if not line.startswith("data:"):
                        continue

                    data_str = line[5:].strip()
                    if not data_str:
                        continue
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if event_name == "token":
                        raw_text += str(data.get("text") or "")
                        now = time.monotonic()
                        if raw_text and (now - last_edit_ts) >= _STREAM_EDIT_INTERVAL_SEC:
                            preview = raw_text[:_STREAM_PREVIEW_MAX_CHARS]
                            if len(raw_text) > _STREAM_PREVIEW_MAX_CHARS:
                                preview += "…"
                            preview_with_cursor = preview + " ▍"
                            if preview_with_cursor != last_preview:
                                try:
                                    await status_msg.edit_text(
                                        preview_with_cursor,
                                        disable_web_page_preview=True,
                                    )
                                    last_preview = preview_with_cursor
                                    last_edit_ts = now
                                except TelegramRetryAfter as retry_exc:
                                    await asyncio.sleep(min(float(retry_exc.retry_after), 3.0))
                                except TelegramBadRequest:
                                    pass
                    elif event_name == "sources":
                        sources = data.get("sources") or []
                    elif event_name == "error":
                        stream_error = str(data.get("message") or "خطا در تولید پاسخ.")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Backend /api/v1/chat/stream request failed: %s", exc)
        await _safe_edit_html(
            status_msg,
            "❌ خطا در ارتباط با موتور پاسخ‌گو. لطفاً چند لحظه بعد دوباره تلاش کنید.",
        )
        return

    if stream_error and not raw_text.strip():
        await _safe_edit_html(status_msg, f"⚠️ {html.escape(stream_error)}")
        return

    answer = raw_text.strip() or "پاسخی دریافت نشد."
    elapsed_sec = time.perf_counter() - t0
    source_urls = {
        int(s["message_id"]): str(s["telegram_url"])
        for s in sources
        if s.get("message_id") and s.get("telegram_url")
    }
    rendered_html = markdown_to_telegram_html(answer, source_urls=source_urls)

    footer_parts = [f"⚡ {_to_persian_digits(f'{elapsed_sec:.1f}')} ثانیه"]
    if active_years:
        footer_parts.append(f"📅 فیلتر: {_format_years_summary(active_years)}")
    if chat_id in _chat_models:
        footer_parts.append(f"🤖 {html.escape(_chat_models[chat_id])}")
    if chat_id in _chat_api_keys:
        footer_parts.append("🔑 کلید شخصی")
    footer_html = "\n\n<i>" + " · ".join(footer_parts) + "</i>"

    chunks = _split_message(rendered_html, limit=MAX_TELEGRAM_MSG_LEN - len(footer_html))
    if chunks:
        chunks[-1] = chunks[-1] + footer_html

    keyboard = _build_sources_keyboard(sources)

    for idx, chunk in enumerate(chunks):
        is_last = idx == len(chunks) - 1
        markup = keyboard if is_last else None
        if idx == 0:
            await _safe_edit_html(status_msg, chunk, reply_markup=markup)
        else:
            await _safe_send_html(bot, chat_id, chunk, reply_markup=markup)


@router.message(F.text & ~F.text.startswith("/"))
async def handle_question(message: Message) -> None:
    """Handle API key submission if awaiting input, otherwise stream RAG answer."""
    chat_id = message.chat.id
    query = (message.text or "").strip()
    if not query:
        return

    if chat_id in _chat_awaiting_api_key:
        try:
            await message.delete()
        except TelegramBadRequest:
            pass

        ok, msg_text = await _validate_and_store_api_key(chat_id, query)
        if not ok:
            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ انصراف", callback_data="api:cancel")]]
            )
            await _safe_send_html(message.bot, chat_id, msg_text, reply_markup=kb)
            return

        user_id = message.from_user.id if message.from_user else None
        quota = await _fetch_quota(chat_id, user_id)
        await _safe_send_html(
            message.bot,
            chat_id,
            f"{msg_text}\n\n" + _render_api_status_text(chat_id, quota),
            reply_markup=_build_api_keyboard(True),
        )
        return

    user_id = message.from_user.id if message.from_user else None
    await _stream_answer(message.bot, chat_id, query, user_id=user_id)
