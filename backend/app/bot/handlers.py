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
from app.utils.persian import normalize_persian_display

logger = logging.getLogger(__name__)
router = Router(name="devtwitter_bot")

# In-memory per-chat year filter (session history itself lives in FastAPI/SQLite)
_chat_year_filters: dict[int, int | None] = {}

MAX_TELEGRAM_MSG_LEN = 4000
_STREAM_EDIT_INTERVAL_SEC = 0.85
_STREAM_PREVIEW_MAX_CHARS = 3800

_SAMPLE_QUESTIONS: dict[str, tuple[str, str]] = {
    "docker": (
        "🐳 ابزارهای مانیتورینگ Docker",
        "ابزارهای سبک برای مانیتورینگ کانتینرهای Docker و دیدن لاگ‌ها در کانال چه چیزهایی معرفی شده؟",
    ),
    "postman": (
        "⚡ جایگزین‌های Postman",
        "ابزارهای جایگزین Postman که در کانال معرفی شده چیست؟",
    ),
    "react2shell": (
        "🛡️ آسیب‌پذیری react2shell",
        "درباره آسیب‌پذیری react2shell یا CVE-2025-55182 در React و Next.js چه نکاتی در کانال گفته شده؟",
    ),
}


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
        label = f"📌 #{pid} · {year}" if year else f"📌 #{pid}"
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
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_start_keyboard() -> InlineKeyboardMarkup:
    """Build welcome keyboard with sample questions, quick menus, and channel link."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=_SAMPLE_QUESTIONS["docker"][0], callback_data="q:docker"
            ),
            InlineKeyboardButton(
                text=_SAMPLE_QUESTIONS["postman"][0], callback_data="q:postman"
            ),
        ],
        [
            InlineKeyboardButton(
                text=_SAMPLE_QUESTIONS["react2shell"][0], callback_data="q:react2shell"
            ),
        ],
        [
            InlineKeyboardButton(text="📅 فیلتر سال", callback_data="menu:year"),
            InlineKeyboardButton(text="📊 آمار آرشیو", callback_data="menu:stats"),
        ],
        [
            InlineKeyboardButton(text="📢 کانال @DevTwitter", url="https://t.me/DevTwitter"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_year_keyboard(years: list[int], active_year: int | None) -> InlineKeyboardMarkup:
    """Build dynamic 3-column year filter inline keyboard."""
    all_label = "✅ همه سال‌ها" if active_year is None else "همه سال‌ها"
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=all_label, callback_data="year:all")]
    ]
    row: list[InlineKeyboardButton] = []
    for yr in sorted(years, reverse=True):
        label = f"✅ {yr}" if active_year == yr else str(yr)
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
    """Rich welcome card with @DevTwitter attribution and quick-start sample questions."""
    stats = await _fetch_stats()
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
        "<b>@DevTwitter</b> (<code>DevTwitter/devtwitter-data</code>) جستجو می‌کنم و پاسخ‌ها را همراه با استناد مستقیم به پست‌های اصلی ارائه می‌دهم.</blockquote>\n\n"
        "💡 همین الان یکی از نمونه‌های زیر را امتحان کنید یا سؤال خودتان را بنویسید:"
    )
    await _safe_send_html(
        message.bot,
        message.chat.id,
        text,
        reply_markup=_build_start_keyboard(),
    )


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    """Attribution and architecture notice."""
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
    text = (
        "📖 <b>راهنمای دستورات DevTwitter AI</b>\n\n"
        "• /new — شروع گفتگوی جدید و پاک‌سازی حافظهٔ چت\n"
        "• /year — منوی شیشه‌ای فیلتر جستجو بر اساس سال\n"
        "• <code>/year 2024</code> یا <code>/year all</code> — تنظیم سریع فیلتر سال\n"
        "• /stats — آمار کامل آرشیو و تفکیک سال‌ها\n"
        "• /about — معرفی منبع و کانال @DevTwitter\n"
        "• /sync — همگام‌سازی جدید آرشیو (مخصوص ادمین)\n\n"
        "💬 برای پرسش و پاسخ، پیام فارسی یا انگلیسی خود را مستقیماً ارسال کنید."
    )
    await _safe_send_html(message.bot, message.chat.id, text)


@router.message(Command("new"))
async def cmd_new(message: Message) -> None:
    """Reset the server-side conversation history for this Telegram chat."""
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
    """Set/clear year filter directly or display dynamic inline year menu."""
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

        if arg.isdigit() and 2015 <= int(arg) <= 2100:
            year_val = int(arg)
            _chat_year_filters[message.chat.id] = year_val
            await _safe_send_html(
                message.bot,
                message.chat.id,
                f"✅ فیلتر سال روی <b>{year_val}</b> تنظیم شد.",
            )
            return

        await _safe_send_html(
            message.bot,
            message.chat.id,
            "⚠️ فرمت سال معتبر نیست. مثال: <code>/year 2024</code> یا <code>/year all</code>",
        )
        return

    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    active = _chat_year_filters.get(message.chat.id)
    status = f"سال <b>{active}</b>" if active else "<b>همه سال‌ها</b>"
    await _safe_send_html(
        message.bot,
        message.chat.id,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: {status}\n\nیک سال را انتخاب کنید:",
        reply_markup=_build_year_keyboard(years, active),
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    """Fetch archive stats from the FastAPI backend and display visual HTML card."""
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
    settings = get_settings()
    allowed_ids = {
        int(x.strip())
        for x in (settings.telegram_admin_ids or "").split(",")
        if x.strip().isdigit()
    }
    user_id = message.from_user.id if message.from_user else None
    if not allowed_ids or user_id not in allowed_ids:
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


@router.callback_query(F.data == "menu:year")
async def cb_menu_year(callback: CallbackQuery) -> None:
    """Show dynamic year filter keyboard."""
    await callback.answer()
    if callback.message is None:
        return
    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    active = _chat_year_filters.get(callback.message.chat.id)
    status = f"سال <b>{active}</b>" if active else "<b>همه سال‌ها</b>"
    await _safe_send_html(
        callback.bot,
        callback.message.chat.id,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: {status}\n\nیک سال را انتخاب کنید:",
        reply_markup=_build_year_keyboard(years, active),
    )


@router.callback_query(F.data.startswith("year:"))
async def cb_select_year(callback: CallbackQuery) -> None:
    """Update active year filter and edit inline keyboard in place."""
    if callback.message is None or callback.data is None:
        await callback.answer()
        return

    chat_id = callback.message.chat.id
    val = callback.data.split(":", 1)[1]
    if val == "all":
        _chat_year_filters.pop(chat_id, None)
        active: int | None = None
        toast = "فیلتر سال روی همه سال‌ها قرار گرفت"
    elif val.isdigit():
        active = int(val)
        _chat_year_filters[chat_id] = active
        toast = f"فیلتر سال روی {active} تنظیم شد"
    else:
        await callback.answer("مقدار نامعتبر")
        return

    stats = await _fetch_stats()
    years = [int(y["year"]) for y in (stats.get("years") or []) if y.get("year")] if stats else []
    if active and active not in years:
        years.append(active)
    status = f"سال <b>{active}</b>" if active else "<b>همه سال‌ها</b>"
    await _safe_edit_html(
        callback.message,
        f"📅 <b>فیلتر سال جستجو</b>\nوضعیت فعلی: {status}\n\nیک سال را انتخاب کنید:",
        reply_markup=_build_year_keyboard(years, active),
    )
    await callback.answer(toast)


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


@router.callback_query(F.data.startswith("q:"))
async def cb_sample_question(callback: CallbackQuery) -> None:
    """Run one of the welcome sample questions."""
    if callback.message is None or callback.data is None:
        await callback.answer()
        return
    key = callback.data.split(":", 1)[1]
    item = _SAMPLE_QUESTIONS.get(key)
    if not item:
        await callback.answer("پرسش یافت نشد")
        return

    _, question = item
    await callback.answer("در حال پرسش...")
    await _safe_send_html(
        callback.bot,
        callback.message.chat.id,
        f"💬 <b>پرسش انتخاب‌شده:</b>\n<i>{html.escape(question)}</i>",
    )
    await _stream_answer(callback.bot, callback.message.chat.id, question)


async def _stream_answer(bot: Bot, chat_id: int, query: str) -> None:
    """Stream RAG answer via SSE and progressively update Telegram message with HTML + sources."""
    t0 = time.perf_counter()
    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    status_msg = await _safe_send_html(
        bot, chat_id, "🔎 <i>در حال جستجو در آرشیو و نگارش پاسخ...</i>"
    )

    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/chat/stream"
    year_filter = _chat_year_filters.get(chat_id)
    payload: dict[str, Any] = {
        "query": query,
        "session_id": f"tg_{chat_id}",
    }
    if year_filter is not None:
        payload["filters"] = {"year": year_filter}

    headers: dict[str, str] = {}
    if settings.bot_internal_secret:
        headers["X-Bot-Secret"] = settings.bot_internal_secret

    raw_text = ""
    sources: list[dict[str, Any]] = []
    stream_error: str | None = None
    last_edit_ts = 0.0
    last_preview = ""

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code == 429:
                    await _safe_edit_html(
                        status_msg,
                        "⏳ تعداد درخواست‌ها زیاد است. لطفاً کمی صبر کنید و دوباره امتحان کنید.",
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

    footer_parts = [f"⚡ {elapsed_sec:.1f} ثانیه"]
    if year_filter is not None:
        footer_parts.append(f"📅 فیلتر: {year_filter}")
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
    """Forward user question to streaming backend via _stream_answer."""
    query = (message.text or "").strip()
    if not query:
        return
    await _stream_answer(message.bot, message.chat.id, query)
