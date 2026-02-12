"""
Users module - track users and chats for lookups and statistics.
Runs silently in the background on every message.
"""

import logging

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes, MessageHandler, filters

from bot.database import db

logger = logging.getLogger(__name__)


async def track_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Track users and chats in the database."""
    user = update.effective_user
    chat = update.effective_chat

    if not user:
        return

    # Upsert user
    try:
        await db.execute(
            """INSERT INTO users (user_id, username, first_name, last_name)
               VALUES ($1, $2, $3, $4)
               ON CONFLICT (user_id) DO UPDATE
               SET username = $2, first_name = $3, last_name = $4""",
            user.id,
            user.username,
            user.first_name,
            user.last_name,
        )
    except Exception as e:
        logger.debug("Failed to track user %s: %s", user.id, e)

    # Upsert chat (if group)
    if chat and chat.type != ChatType.PRIVATE:
        try:
            await db.execute(
                """INSERT INTO chats (chat_id, chat_name, chat_type)
                   VALUES ($1, $2, $3)
                   ON CONFLICT (chat_id) DO UPDATE
                   SET chat_name = $2, chat_type = $3""",
                chat.id,
                chat.title,
                chat.type,
            )
        except Exception as e:
            logger.debug("Failed to track chat %s: %s", chat.id, e)

        # Track membership
        try:
            await db.execute(
                """INSERT INTO chat_members (chat_id, user_id)
                   VALUES ($1, $2)
                   ON CONFLICT (chat_id, user_id) DO NOTHING""",
                chat.id,
                user.id,
            )
        except Exception as e:
            logger.debug("Failed to track membership: %s", e)


def setup(app) -> None:
    """Register users tracking handler (runs on every message, group 1)."""
    app.add_handler(
        MessageHandler(filters.ALL, track_user),
        group=1,
    )
