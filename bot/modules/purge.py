"""
Purge module - bulk delete messages.
Mirrors Rose's /purge, /del commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import can_delete

logger = logging.getLogger(__name__)


@admin_required
async def purge_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Purge messages from replied message to current. Usage: /purge (reply to a message)"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_delete(update, context):
        await message.reply_text("I don't have permission to delete messages.")
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a message to purge from that point.")
        return

    start_msg_id = message.reply_to_message.message_id
    end_msg_id = message.message_id
    deleted = 0

    for msg_id in range(start_msg_id, end_msg_id + 1):
        try:
            await context.bot.delete_message(chat.id, msg_id)
            deleted += 1
        except Exception:
            pass

    try:
        status_msg = await context.bot.send_message(
            chat.id, f"Purged {deleted} messages."
        )
        # Auto-delete the status message after 3 seconds
        import asyncio
        await asyncio.sleep(3)
        await status_msg.delete()
    except Exception:
        pass


@admin_required
async def delete_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete a single message. Usage: /del (reply to a message)"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_delete(update, context):
        await message.reply_text("I don't have permission to delete messages.")
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a message to delete it.")
        return

    try:
        await message.reply_to_message.delete()
        await message.delete()
    except Exception as e:
        await message.reply_text(f"Failed to delete: {e}")


def setup(app) -> None:
    """Register purge module handlers."""
    app.add_handler(CommandHandler("purge", purge_messages))
    app.add_handler(CommandHandler("del", delete_message))
