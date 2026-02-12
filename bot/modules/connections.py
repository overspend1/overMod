"""
Connections module - connect to a group from PM.
Mirrors Rose's /connect, /disconnect, /connection commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.chat_status import is_user_admin
from bot.database import db

logger = logging.getLogger(__name__)


async def connect_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Connect to a group from PM. Usage: /connect <chat_id>"""
    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if chat.type != ChatType.PRIVATE:
        # In groups, connect the user to this group
        chat_id = chat.id
        chat_name = chat.title
    else:
        if not args:
            await message.reply_text("Usage: /connect <chat_id>")
            return
        try:
            chat_id = int(args[0])
        except ValueError:
            await message.reply_text("Invalid chat ID.")
            return

        # Verify user is admin of the target chat
        if not await is_user_admin(update, context, user.id, chat_id):
            await message.reply_text("You need to be an admin in that chat to connect.")
            return

        try:
            target_chat = await context.bot.get_chat(chat_id)
            chat_name = target_chat.title
        except Exception:
            await message.reply_text("Could not find that chat. Make sure I'm a member there.")
            return

    await db.execute(
        """INSERT INTO connections (user_id, chat_id) VALUES ($1, $2)
           ON CONFLICT (user_id) DO UPDATE SET chat_id = $2""",
        user.id, chat_id,
    )

    await message.reply_text(
        f"Connected to <b>{chat_name}</b>!\n"
        "You can now manage that group from PM.",
        parse_mode=ParseMode.HTML,
    )


async def disconnect_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Disconnect from the connected group. Usage: /disconnect"""
    user = update.effective_user
    message = update.effective_message

    result = await db.execute(
        "DELETE FROM connections WHERE user_id = $1", user.id
    )

    if result == "DELETE 0":
        await message.reply_text("You're not connected to any chat.")
    else:
        await message.reply_text("Disconnected from chat.")


async def connection_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current connection. Usage: /connection"""
    user = update.effective_user
    message = update.effective_message

    row = await db.fetchrow(
        "SELECT chat_id FROM connections WHERE user_id = $1", user.id
    )

    if not row:
        await message.reply_text("You're not connected to any chat.")
        return

    try:
        chat = await context.bot.get_chat(row["chat_id"])
        await message.reply_text(
            f"You're connected to: <b>{chat.title}</b> ({row['chat_id']})",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        await message.reply_text(
            f"You're connected to chat ID: {row['chat_id']}"
        )


def setup(app) -> None:
    """Register connection module handlers."""
    app.add_handler(CommandHandler("connect", connect_chat))
    app.add_handler(CommandHandler("disconnect", disconnect_chat))
    app.add_handler(CommandHandler("connection", connection_info))
