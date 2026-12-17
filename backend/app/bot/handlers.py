"""aiogram v3 handlers for the DevTwitter AI Telegram bot."""

from __future__ import annotations

import logging
import httpx
from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.config import get_settings
from app.utils.persian import normalize_persian_display

logger = logging.getLogger(__name__)
router = Router(name="devtwitter_bot")

# In-memory per-chat year filter (session history itself lives in FastAPI/SQLite)
_chat_year_filters: dict[int, int | None] = {}

MAX_TELEGRAM_MSG_LEN = 4000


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


def _build_sources_keyboard(sources: list[dict]) -> InlineKeyboardMarkup | None:
    """Build inline URL buttons for cited @DevTwitter posts (deduplicated, max 5)."""
    buttons: list[list[InlineKeyboardButton]] = []
    seen_ids: set[int] = set()
    for src in sources:
        msg_id = src.get("message_id")
        url = src.get("telegram_url")
        if not msg_id or not url or msg_id in seen_ids:
            continue
        seen_ids.add(int(msg_id))
        buttons.append(
            [InlineKeyboardButton(text=f"📌 Post #{msg_id}", url=str(url))]
        )
        if len(buttons) >= 5:
            break
    return InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    """Welcome message with @DevTwitter channel attribution."""
    text = (
        "سلام! 👋 به دستیار هوشمند **DevTwitter AI** خوش آمدید.\n\n"
        "من می‌توانم به پرسش‌های برنامه‌نویسی و فنی شما بر اساس آرشیو کانال "
        "@DevTwitter (`DevTwitter/devtwitter-data`) پاسخ دهم و دقیقاً به پست‌های منبع ارجاع بدهم.\n\n"
        "کافیست سوال خود را بپرسید یا از /help برای دیدن دستورات استفاده کنید."
    )
    await message.answer(text, parse_mode="Markdown")


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    """Attribution and architecture notice."""
    text = (
        "ℹ️ **درباره DevTwitter AI**\n\n"
        "این دستیار بر پایه آرشیو عمومی کانال تلگرام **@DevTwitter** "
        "(`https://github.com/DevTwitter/devtwitter-data`) ساخته شده است.\n"
        "تمام پاسخ‌ها با بازیابی هیبریدی (Dense + BM25) و ارجاع مستقیم به پست‌های اصلی تولید می‌شوند."
    )
    await message.answer(text, parse_mode="Markdown")


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """List available bot commands."""
    text = (
        "📖 **دستورات ربات:**\n"
        "• `/year <سال>` — فیلتر کردن جستجو روی یک سال خاص (مثلاً `/year 2024`)\n"
        "• `/year all` — حذف فیلتر سال\n"
        "• `/stats` — آمار آرشیو ایندکس‌شده\n"
        "• `/sync` — شروع همگام‌سازی جدید (ادمین)\n"
        "• `/about` — معرفی منبع و کانال @DevTwitter\n\n"
        "برای پرسش و پاسخ، پیام خود را مستقیماً ارسال کنید."
    )
    await message.answer(text, parse_mode="Markdown")


@router.message(Command("year"))
async def cmd_year(message: Message) -> None:
    """Set or clear the per-chat year filter."""
    raw = (message.text or "").split(maxsplit=1)
    if len(raw) < 2:
        current = _chat_year_filters.get(message.chat.id)
        status = f"سال **{current}**" if current else "**همه سال‌ها**"
        await message.answer(
            f"فیلتر فعلی: {status}\nبرای تغییر بنویسید: `/year 2024` یا `/year all`",
            parse_mode="Markdown",
        )
        return

    arg = normalize_persian_display(raw[1].strip().lower())
    if arg in {"all", "همه", "clear", "reset"}:
        _chat_year_filters.pop(message.chat.id, None)
        await message.answer("✅ فیلتر سال حذف شد؛ جستجو روی همه سال‌ها انجام می‌شود.")
        return

    if arg.isdigit() and 2015 <= int(arg) <= 2100:
        year_val = int(arg)
        _chat_year_filters[message.chat.id] = year_val
        await message.answer(f"✅ فیلتر سال روی **{year_val}** تنظیم شد.", parse_mode="Markdown")
        return

    await message.answer("⚠️ فرمت سال معتبر نیست. مثال: `/year 2024` یا `/year all`", parse_mode="Markdown")


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    """Fetch archive stats from the FastAPI backend."""
    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/stats"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Failed to fetch /api/v1/stats: %s", exc)
        await message.answer("❌ خطا در دریافت آمار از سرور بک‌اند.")
        return

    total = data.get("total_posts", 0)
    years = data.get("years", [])
    years_str = ", ".join(f"{y['year']} ({y['count']})" for y in years) if years else "—"
    last_sync = data.get("last_sync_at") or "نامشخص"
    text = (
        f"📊 **آمار آرشیو DevTwitter**\n"
        f"• کل پست‌های ایندکس‌شده: **{total}**\n"
        f"• تفکیک سال‌ها: {years_str}\n"
        f"• آخرین همگام‌سازی: `{last_sync}`"
    )
    await message.answer(text, parse_mode="Markdown")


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
        await message.answer("⛔ این دستور فقط برای ادمین‌های مجاز ربات فعال است.")
        return

    if not settings.admin_api_key:
        await message.answer("⚠️ کلید ادمین (`ADMIN_API_KEY`) در سرور تنظیم نشده است.", parse_mode="Markdown")
        return

    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/sync"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers={"X-Admin-Key": settings.admin_api_key})
            if resp.status_code == 401 or resp.status_code == 403:
                await message.answer("⛔ عدم دسترسی ادمین برای همگام‌سازی.")
                return
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Failed to trigger /api/v1/sync: %s", exc)
        await message.answer("❌ خطا در ارسال درخواست همگام‌سازی به بک‌اند.")
        return

    status = data.get("status", "started")
    await message.answer(f"🔄 وضعیت همگام‌سازی: `{status}`", parse_mode="Markdown")


@router.message(F.text & ~F.text.startswith("/"))
async def handle_question(message: Message) -> None:
    """Forward user question to POST /api/v1/chat with X-Bot-Secret and tg_<chat_id>."""
    query = (message.text or "").strip()
    if not query:
        return

    await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    settings = get_settings()
    url = f"{settings.backend_api_url.rstrip('/')}/api/v1/chat"
    year_filter = _chat_year_filters.get(message.chat.id)
    payload: dict = {
        "query": query,
        "session_id": f"tg_{message.chat.id}",
    }
    if year_filter is not None:
        payload["filters"] = {"year": year_filter}

    headers: dict[str, str] = {}
    if settings.bot_internal_secret:
        headers["X-Bot-Secret"] = settings.bot_internal_secret

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 429:
                await message.answer("⏳ تعداد درخواست‌ها زیاد است. لطفاً کمی صبر کنید و دوباره امتحان کنید.")
                return
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.exception("Backend /api/v1/chat request failed: %s", exc)
        await message.answer("❌ خطا در ارتباط با موتور پاسخ‌گو. لطفاً چند لحظه بعد دوباره تلاش کنید.")
        return

    answer = (data.get("answer") or "پاسخی دریافت نشد.").strip()
    sources = data.get("sources") or []
    keyboard = _build_sources_keyboard(sources)

    chunks = _split_message(answer)
    for idx, chunk in enumerate(chunks):
        is_last = idx == len(chunks) - 1
        await message.answer(
            chunk,
            reply_markup=keyboard if is_last else None,
            disable_web_page_preview=True,
        )
