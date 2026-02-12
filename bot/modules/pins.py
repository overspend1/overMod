"""
Pins module - pin management.
Mirrors Rose's /pin, /unpin, /unpinall, /pinned, /antichannelpin,
/cleanlinked commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import can_pin
from bot.database import db

logger = logging.getLogger(__name__)


@admin_required
async def pin_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Pin a message. Usage: /pin [loud|silent] (reply to message)"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_pin(update, context):
        await message.reply_text("I don't have permission to pin messages.")
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a message to pin it.")
        return

    args = context.args
    disable_notification = True
    if args and args[0].lower() in ("loud", "notify"):
        disable_notification = False

    try:
        await message.reply_to_message.pin(disable_notification=disable_notification)
        await message.reply_text("Pinned!")
    except Exception as e:
        await message.reply_text(f"Failed to pin: {e}")


@admin_required
async def unpin_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unpin a message. Usage: /unpin (reply to message) or /unpin to unpin latest"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_pin(update, context):
        await message.reply_text("I don't have permission to unpin messages.")
        return

    try:
        if message.reply_to_message:
            await message.reply_to_message.unpin()
        else:
            await chat.unpin_message()
        await message.reply_text("Unpinned!")
    except Exception as e:
        await message.reply_text(f"Failed to unpin: {e}")


@admin_required
async def unpin_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unpin all messages. Usage: /unpinall"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_pin(update, context):
        await message.reply_text("I don't have permission to unpin messages.")
        return

    try:
        await chat.unpin_all_messages()
        await message.reply_text("Unpinned all messages!")
    except Exception as e:
        await message.reply_text(f"Failed to unpin all: {e}")


async def pinned_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get the current pinned message. Usage: /pinned"""
    chat = update.effective_chat
    message = update.effective_message

    try:
        chat_info = await context.bot.get_chat(chat.id)
        if chat_info.pinned_message:
            pinned = chat_info.pinned_message
            await message.reply_text(
                f"The pinned message is:\n{pinned.link or 'No link available'}",
            )
        else:
            await message.reply_text("No pinned message in this chat.")
    except Exception as e:
        await message.reply_text(f"Failed to get pinned message: {e}")


@admin_required
async def anti_channel_pin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toggle anti-channel pin. Usage: /antichannelpin [on|off]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        row = await db.fetchrow(
            "SELECT anti_channel_pin FROM pin_settings WHERE chat_id = $1", chat.id
        )
        current = row["anti_channel_pin"] if row else False
        status = "enabled" if current else "disabled"
        await message.reply_text(f"Anti-channel pin is {status}.")
        return

    value = args[0].lower()
    enabled = value in ("on", "yes", "true", "1")

    await db.execute(
        """INSERT INTO pin_settings (chat_id, anti_channel_pin) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET anti_channel_pin = $2""",
        chat.id, enabled,
    )

    status = "enabled" if enabled else "disabled"
    await message.reply_text(f"Anti-channel pin {status}.")


@admin_required
async def clean_linked(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toggle clean linked channel pins. Usage: /cleanlinked [on|off]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        row = await db.fetchrow(
            "SELECT clean_linked FROM pin_settings WHERE chat_id = $1", chat.id
        )
        current = row["clean_linked"] if row else False
        status = "enabled" if current else "disabled"
        await message.reply_text(f"Clean linked pins is {status}.")
        return

    value = args[0].lower()
    enabled = value in ("on", "yes", "true", "1")

    await db.execute(
        """INSERT INTO pin_settings (chat_id, clean_linked) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET clean_linked = $2""",
        chat.id, enabled,
    )

    status = "enabled" if enabled else "disabled"
    await message.reply_text(f"Clean linked pins {status}.")


async def check_channel_pin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check and handle channel pins (anti-channel-pin and clean-linked)."""
    chat = update.effective_chat
    message = update.effective_message

    if not chat or chat.type == ChatType.PRIVATE or not message:
        return

    # Check if this is a pinned service message from linked channel
    if message.pinned_message and message.pinned_message.sender_chat:
        row = await db.fetchrow(
            "SELECT anti_channel_pin, clean_linked FROM pin_settings WHERE chat_id = $1",
            chat.id,
        )
        if not row:
            return

        if row["anti_channel_pin"]:
            try:
                await message.pinned_message.unpin()
            except Exception:
                pass

        if row["clean_linked"]:
            try:
                await message.delete()
            except Exception:
                pass


def setup(app) -> None:
    """Register pins module handlers."""
    app.add_handler(CommandHandler("pin", pin_message))
    app.add_handler(CommandHandler("unpin", unpin_message))
    app.add_handler(CommandHandler("unpinall", unpin_all))
    app.add_handler(CommandHandler("pinned", pinned_message))
    app.add_handler(CommandHandler("antichannelpin", anti_channel_pin))
    app.add_handler(CommandHandler("cleanlinked", clean_linked))
    app.add_handler(
        MessageHandler(filters.StatusUpdate.PINNED_MESSAGE, check_channel_pin),
        group=15,
    )
