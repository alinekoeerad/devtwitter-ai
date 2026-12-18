"""Entrypoint for the DevTwitter AI Telegram Bot (aiogram v3)."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from app.bot.handlers import router
from app.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

_PLACEHOLDER_TOKENS = {"", "your_telegram_bot_token", "changeme"}


async def main() -> None:
    """Start long polling if bot is enabled and configured; otherwise exit cleanly."""
    settings = get_settings()
    token = (settings.telegram_bot_token or "").strip()

    if not settings.enable_telegram_bot:
        logger.info("ENABLE_TELEGRAM_BOT is false; exiting cleanly.")
        return

    if token in _PLACEHOLDER_TOKENS:
        logger.warning(
            "TELEGRAM_BOT_TOKEN is unset or placeholder; skipping bot startup cleanly."
        )
        return

    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="شروع و معرفی ربات"),
                BotCommand(command="new", description="شروع گفتگوی جدید (پاک‌سازی حافظه)"),
                BotCommand(command="year", description="فیلتر جستجو بر اساس سال"),
                BotCommand(command="api", description="تنظیم کلید شخصی Gemini و سهمیه"),
                BotCommand(command="model", description="انتخاب مدل هوش مصنوعی Gemini"),
                BotCommand(command="stats", description="آمار آرشیو ایندکس‌شده"),
                BotCommand(command="help", description="راهنمای دستورات"),
                BotCommand(command="about", description="درباره منبع و @DevTwitter"),
            ]
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not register Telegram bot menu commands: %s", exc)

    logger.info(
        "Starting DevTwitter AI Telegram Bot (backend=%s)", settings.backend_api_url
    )
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
