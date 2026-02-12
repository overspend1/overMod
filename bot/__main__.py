"""
overMod - Main entry point.
A modular Telegram group management bot made by @overspend1.
Uses python-telegram-bot v20+ (async) with NeonDB (PostgreSQL).
"""

import importlib
import logging
import sys

from telegram.ext import Application

from bot.config import config
from bot.database import db
from bot.modules import ALL_MODULES

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)
# Reduce noise from httpx
logging.getLogger("httpx").setLevel(logging.WARNING)


async def post_init(application: Application) -> None:
    """Run after the bot application is initialized."""
    logger.info("Connecting to NeonDB...")
    await db.connect()
    await db.setup_tables()
    logger.info("Database ready.")

    bot_info = await application.bot.get_me()
    logger.info("Bot started: @%s (%s)", bot_info.username, bot_info.id)

    if config.LOG_GROUP_ID:
        try:
            await application.bot.send_message(
                config.LOG_GROUP_ID,
                f"<b>overMod started!</b>\n"
                f"Bot: @{bot_info.username}\n"
                f"Modules loaded: {len(ALL_MODULES)}",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("Failed to send startup message to log group: %s", e)


async def post_shutdown(application: Application) -> None:
    """Run on bot shutdown."""
    logger.info("Shutting down...")
    await db.disconnect()
    logger.info("Goodbye.")


def load_modules(application: Application) -> None:
    """Dynamically load all bot modules."""
    for module_name in ALL_MODULES:
        try:
            module = importlib.import_module(f"bot.modules.{module_name}")
            if hasattr(module, "setup"):
                module.setup(application)
                logger.info("Loaded module: %s", module_name)
            else:
                logger.warning("Module %s has no setup() function", module_name)
        except Exception as e:
            logger.error("Failed to load module %s: %s", module_name, e)
            raise


def main() -> None:
    """Build and run the bot."""
    config.validate()

    builder = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
    )

    application = builder.build()

    # Load all modules
    load_modules(application)

    logger.info("All %d modules loaded. Starting polling...", len(ALL_MODULES))

    # Use webhook if configured, otherwise polling
    if config.WEBHOOK_URL:
        application.run_webhook(
            listen="0.0.0.0",
            port=config.PORT,
            url_path=config.BOT_TOKEN,
            webhook_url=f"{config.WEBHOOK_URL}/{config.BOT_TOKEN}",
            allowed_updates=[
                "message",
                "edited_message",
                "callback_query",
                "chat_member",
                "my_chat_member",
            ],
        )
    else:
        application.run_polling(
            allowed_updates=[
                "message",
                "edited_message",
                "callback_query",
                "chat_member",
                "my_chat_member",
            ],
            drop_pending_updates=True,
        )


if __name__ == "__main__":
    main()
