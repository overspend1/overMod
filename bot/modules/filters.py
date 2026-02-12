"""
Filters module - custom keyword auto-replies.
Mirrors Rose's /filter, /filters, /stop commands.
"""

import logging
import re

from telegram import Update, InlineKeyboardMarkup
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.string_utils import button_markdown_parser, build_keyboard
from bot.helpers.chat_status import is_user_admin
from bot.database import db

logger = logging.getLogger(__name__)

# Message type constants
TEXT = 0
PHOTO = 1
VIDEO = 2
DOCUMENT = 3
AUDIO = 4
VOICE = 5
STICKER = 6
ANIMATION = 7


@admin_required
async def add_filter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Add a filter. Usage: /filter <keyword> <reply> or reply to a message."""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text
    if not text:
        return

    parts = text.split(None, 2)
    if len(parts) < 2:
        await message.reply_text(
            "Usage: /filter <keyword> <reply>\n"
            "Or reply to a message with /filter <keyword>"
        )
        return

    keyword = parts[1].lower()

    # Check if replying to a media message
    if message.reply_to_message:
        reply_msg = message.reply_to_message
        reply_text = parts[2] if len(parts) > 2 else (reply_msg.text or reply_msg.caption or "")
        msgtype, file_id = get_message_type(reply_msg)
    else:
        if len(parts) < 3:
            await message.reply_text("You need to provide a reply for the filter.")
            return
        reply_text = parts[2]
        msgtype = TEXT
        file_id = None

    # Parse buttons from text
    reply_text, buttons = button_markdown_parser(reply_text)

    await db.execute(
        """INSERT INTO filters (chat_id, keyword, reply, msgtype, file_id)
           VALUES ($1, $2, $3, $4, $5)
           ON CONFLICT (chat_id, keyword) DO UPDATE
           SET reply = $3, msgtype = $4, file_id = $5""",
        chat.id, keyword, reply_text, msgtype, file_id,
    )

    await message.reply_text(
        f"Filter for <code>{keyword}</code> added!",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def stop_filter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove a filter. Usage: /stop <keyword>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /stop <keyword>")
        return

    keyword = args[0].lower()
    result = await db.execute(
        "DELETE FROM filters WHERE chat_id = $1 AND keyword = $2",
        chat.id, keyword,
    )

    if result == "DELETE 0":
        await message.reply_text("That filter doesn't exist.")
    else:
        await message.reply_text(
            f"Filter for <code>{keyword}</code> removed.",
            parse_mode=ParseMode.HTML,
        )


async def list_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all filters in this chat. Usage: /filters"""
    chat = update.effective_chat
    message = update.effective_message

    rows = await db.fetch("SELECT keyword FROM filters WHERE chat_id = $1", chat.id)
    if not rows:
        await message.reply_text("No filters in this chat.")
        return

    filter_list = [f"  - <code>{row['keyword']}</code>" for row in rows]
    text = f"<b>Filters in {chat.title}:</b>\n" + "\n".join(filter_list)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def check_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check incoming messages against filters."""
    chat = update.effective_chat
    message = update.effective_message

    if not chat or chat.type == ChatType.PRIVATE or not message or not message.text:
        return

    rows = await db.fetch(
        "SELECT keyword, reply, msgtype, file_id FROM filters WHERE chat_id = $1", chat.id
    )
    if not rows:
        return

    msg_text = message.text.lower()
    for row in rows:
        pattern = r"(?:^|\W)" + re.escape(row["keyword"]) + r"(?:\W|$)"
        if re.search(pattern, msg_text):
            await send_filter_reply(message, row)
            break


async def send_filter_reply(message, filter_data: dict) -> None:
    """Send the filter reply with appropriate media type."""
    reply_text = filter_data["reply"]
    msgtype = filter_data["msgtype"]
    file_id = filter_data["file_id"]

    # Parse buttons
    text, buttons = button_markdown_parser(reply_text)
    keyboard = InlineKeyboardMarkup(build_keyboard(buttons)) if buttons else None

    try:
        if msgtype == TEXT or not file_id:
            await message.reply_text(
                text or "No content set for this filter.",
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
        elif msgtype == PHOTO:
            await message.reply_photo(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif msgtype == VIDEO:
            await message.reply_video(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif msgtype == DOCUMENT:
            await message.reply_document(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif msgtype == AUDIO:
            await message.reply_audio(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif msgtype == VOICE:
            await message.reply_voice(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif msgtype == STICKER:
            await message.reply_sticker(file_id, reply_markup=keyboard)
        elif msgtype == ANIMATION:
            await message.reply_animation(file_id, caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    except Exception as e:
        logger.error("Failed to send filter reply: %s", e)


def get_message_type(message) -> tuple[int, str | None]:
    """Determine the message type and file_id."""
    if message.photo:
        return PHOTO, message.photo[-1].file_id
    elif message.video:
        return VIDEO, message.video.file_id
    elif message.document:
        return DOCUMENT, message.document.file_id
    elif message.audio:
        return AUDIO, message.audio.file_id
    elif message.voice:
        return VOICE, message.voice.file_id
    elif message.sticker:
        return STICKER, message.sticker.file_id
    elif message.animation:
        return ANIMATION, message.animation.file_id
    return TEXT, None


def setup(app) -> None:
    """Register filters module handlers."""
    app.add_handler(CommandHandler("filter", add_filter))
    app.add_handler(CommandHandler("stop", stop_filter))
    app.add_handler(CommandHandler("filters", list_filters))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, check_filters),
        group=12,
    )
