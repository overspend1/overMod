"""
Log channel module - log admin actions to a channel.
Mirrors Rose's /logchannel, /setlog, /unsetlog commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_creator
from bot.database import db

logger = logging.getLogger(__name__)


async def get_log_channel(chat_id: int) -> int | None:
    """Get the log channel for a chat."""
    row = await db.fetchrow("SELECT log_channel FROM log_channels WHERE chat_id = $1", chat_id)
    return row["log_channel"] if row else None


async def send_log(context, chat_id: int, log_text: str) -> None:
    """Send a log message to the configured log channel."""
    channel_id = await get_log_channel(chat_id)
    if not channel_id:
        return

    try:
        await context.bot.send_message(
            channel_id,
            log_text,
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        logger.error("Failed to send log to channel %s: %s", channel_id, e)


@admin_required
async def log_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current log channel. Usage: /logchannel"""
    chat = update.effective_chat
    message = update.effective_message

    channel_id = await get_log_channel(chat.id)
    if channel_id:
        try:
            channel = await context.bot.get_chat(channel_id)
            await message.reply_text(f"Log channel: <b>{channel.title}</b>", parse_mode=ParseMode.HTML)
        except Exception:
            await message.reply_text(f"Log channel ID: {channel_id}")
    else:
        await message.reply_text("No log channel set for this chat.")


@admin_required
async def set_log(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the log channel. Usage: /setlog (in the target channel, forwarded from group)

    Or: /setlog <channel_id> (in the group)
    """
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message
    args = context.args

    if args:
        try:
            channel_id = int(args[0])
        except ValueError:
            await message.reply_text("Invalid channel ID.")
            return

        # Verify bot is admin in the channel
        try:
            member = await context.bot.get_chat_member(channel_id, context.bot.id)
            if not member.can_post_messages:
                await message.reply_text("I need to be an admin with post permissions in that channel.")
                return
        except Exception:
            await message.reply_text("I couldn't access that channel. Make sure I'm an admin there.")
            return

        await db.execute(
            """INSERT INTO log_channels (chat_id, log_channel) VALUES ($1, $2)
               ON CONFLICT (chat_id) DO UPDATE SET log_channel = $2""",
            chat.id, channel_id,
        )
        await message.reply_text("Log channel set!")
        return

    # If used in a channel with a forwarded message from a group
    if message.forward_from_chat:
        group_id = message.forward_from_chat.id
        await db.execute(
            """INSERT INTO log_channels (chat_id, log_channel) VALUES ($1, $2)
               ON CONFLICT (chat_id) DO UPDATE SET log_channel = $2""",
            group_id, chat.id,
        )
        await message.reply_text(f"Log channel set for chat {group_id}!")
    else:
        await message.reply_text(
            "Usage:\n"
            "  /setlog <channel_id> - in the group\n"
            "  Forward a message from the group to the channel, then /setlog"
        )


@admin_required
async def unset_log(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove the log channel. Usage: /unsetlog"""
    chat = update.effective_chat
    message = update.effective_message

    result = await db.execute("DELETE FROM log_channels WHERE chat_id = $1", chat.id)
    if result == "DELETE 0":
        await message.reply_text("No log channel was set.")
    else:
        await message.reply_text("Log channel removed.")


def setup(app) -> None:
    """Register log channel module handlers."""
    app.add_handler(CommandHandler("logchannel", log_channel_cmd))
    app.add_handler(CommandHandler("setlog", set_log))
    app.add_handler(CommandHandler("unsetlog", unset_log))
