"""
Anti-flood module - protect groups from message flooding.
Mirrors Rose's /setflood, /flood, /setfloodmode commands.
"""

import logging
from collections import defaultdict
from typing import Optional

from telegram import Update, ChatPermissions
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, can_restrict
from bot.helpers.message_utils import mention_html
from bot.database import db

logger = logging.getLogger(__name__)

# In-memory flood tracking: {chat_id: {user_id: count}}
FLOOD_COUNT: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
FLOOD_LAST_MSG: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))


async def get_flood_settings(chat_id: int) -> tuple[int, str]:
    """Get flood limit and action for a chat."""
    row = await db.fetchrow("SELECT flood_limit, flood_action FROM antiflood WHERE chat_id = $1", chat_id)
    if row:
        return row["flood_limit"], row["flood_action"]
    return 0, "ban"


async def check_flood(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check if a user is flooding the chat."""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if not user or not chat or chat.type == ChatType.PRIVATE:
        return

    if await is_user_admin(update, context, user.id):
        return

    flood_limit, flood_action = await get_flood_settings(chat.id)
    if flood_limit == 0:
        return

    FLOOD_COUNT[chat.id][user.id] += 1
    count = FLOOD_COUNT[chat.id][user.id]

    if count >= flood_limit:
        FLOOD_COUNT[chat.id][user.id] = 0

        if not await can_restrict(update, context):
            return

        user_mention = mention_html(user.id, user.full_name)

        try:
            if flood_action == "ban":
                await chat.ban_member(user.id)
                await message.reply_text(
                    f"Flooding detected! {user_mention} has been banned.",
                    parse_mode=ParseMode.HTML,
                )
            elif flood_action == "kick":
                await chat.ban_member(user.id)
                await chat.unban_member(user.id)
                await message.reply_text(
                    f"Flooding detected! {user_mention} has been kicked.",
                    parse_mode=ParseMode.HTML,
                )
            elif flood_action == "mute":
                permissions = ChatPermissions(can_send_messages=False)
                await chat.restrict_member(user.id, permissions=permissions)
                await message.reply_text(
                    f"Flooding detected! {user_mention} has been muted.",
                    parse_mode=ParseMode.HTML,
                )
            elif flood_action == "warn":
                # Delegate to warns module
                from bot.modules.warns import warn_user_internal
                await warn_user_internal(chat.id, user.id, "Flooding", context)
                await message.reply_text(
                    f"Flooding detected! {user_mention} has been warned.",
                    parse_mode=ParseMode.HTML,
                )
        except Exception as e:
            logger.error("Failed to apply flood action: %s", e)


@admin_required
async def set_flood(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the flood limit. Usage: /setflood <number|off>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /setflood <number|off>")
        return

    value = args[0].lower()
    if value in ("off", "no", "0"):
        limit = 0
    elif value.isdigit():
        limit = int(value)
        if limit < 0:
            await message.reply_text("Flood limit must be a positive number.")
            return
    else:
        await message.reply_text("Invalid argument. Use a number or 'off'.")
        return

    await db.execute(
        """INSERT INTO antiflood (chat_id, flood_limit) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET flood_limit = $2""",
        chat.id, limit,
    )

    if limit == 0:
        await message.reply_text("Anti-flood has been disabled.")
    else:
        await message.reply_text(f"Anti-flood has been set to {limit} messages.")


@admin_required
async def flood_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current flood settings. Usage: /flood"""
    chat = update.effective_chat
    message = update.effective_message

    limit, action = await get_flood_settings(chat.id)
    if limit == 0:
        await message.reply_text("Anti-flood is currently disabled.")
    else:
        await message.reply_text(
            f"Anti-flood is set to {limit} messages.\n"
            f"Action on flood: {action}"
        )


@admin_required
async def set_flood_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set flood action mode. Usage: /setfloodmode <ban|kick|mute|warn>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /setfloodmode <ban|kick|mute|warn>")
        return

    action = args[0].lower()
    if action not in ("ban", "kick", "mute", "warn"):
        await message.reply_text("Invalid mode. Choose from: ban, kick, mute, warn")
        return

    await db.execute(
        """INSERT INTO antiflood (chat_id, flood_action) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET flood_action = $2""",
        chat.id, action,
    )

    await message.reply_text(f"Flood action mode set to: {action}")


def setup(app) -> None:
    """Register antiflood module handlers."""
    app.add_handler(CommandHandler("setflood", set_flood))
    app.add_handler(CommandHandler("flood", flood_info))
    app.add_handler(CommandHandler("setfloodmode", set_flood_mode))
    # Message handler for flood checking (group 10 to not interfere)
    app.add_handler(
        MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, check_flood),
        group=10,
    )
