"""Entrypoint for the DevTwitter AI Telegram Bot (aiogram v3)."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher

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
