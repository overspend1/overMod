"""
Notes module - save and retrieve notes.
Mirrors Rose's /save, /get, #notename, /notes, /clear, /clearall commands.
"""

import logging

from telegram import Update, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.string_utils import button_markdown_parser, build_keyboard
from bot.modules.filters import get_message_type, TEXT, PHOTO, VIDEO, DOCUMENT, AUDIO, VOICE, STICKER, ANIMATION
from bot.database import db

logger = logging.getLogger(__name__)


@admin_required
async def save_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Save a note. Usage: /save <name> <content> or reply to a message."""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text or ""
    parts = text.split(None, 2)

    if len(parts) < 2:
        await message.reply_text(
            "Usage: /save <notename> <content>\n"
            "Or reply to a message with /save <notename>"
        )
        return

    note_name = parts[1].lower().lstrip("#")

    # Check if replying to a message with media
    if message.reply_to_message:
        reply_msg = message.reply_to_message
        note_value = parts[2] if len(parts) > 2 else (reply_msg.text or reply_msg.caption or "")
        msgtype, file_id = get_message_type(reply_msg)
    else:
        if len(parts) < 3:
            await message.reply_text("You need to provide content for the note.")
            return
        note_value = parts[2]
        msgtype = TEXT
        file_id = None

    # Parse buttons
    note_value, buttons_data = button_markdown_parser(note_value)
    has_buttons = len(buttons_data) > 0

    await db.execute(
        """INSERT INTO notes (chat_id, name, value, msgtype, file_id, has_buttons)
           VALUES ($1, $2, $3, $4, $5, $6)
           ON CONFLICT (chat_id, name) DO UPDATE
           SET value = $3, msgtype = $4, file_id = $5, has_buttons = $6""",
        chat.id, note_name, note_value, msgtype, file_id, has_buttons,
    )

    # Save buttons
    if has_buttons:
        await db.execute(
            "DELETE FROM note_buttons WHERE chat_id = $1 AND note_name = $2",
            chat.id, note_name,
        )
        for btn in buttons_data:
            await db.execute(
                """INSERT INTO note_buttons (chat_id, note_name, button_name, button_url, same_line)
                   VALUES ($1, $2, $3, $4, $5)""",
                chat.id, note_name, btn["name"], btn["url"], btn.get("same_line", False),
            )

    await message.reply_text(
        f"Note <code>{note_name}</code> saved!",
        parse_mode=ParseMode.HTML,
    )


async def get_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get a note. Usage: /get <name> or #notename"""
    chat = update.effective_chat
    message = update.effective_message

    # Determine note name from command or hashtag
    if message.text.startswith("/get"):
        args = context.args
        if not args:
            await message.reply_text("Usage: /get <notename>")
            return
        note_name = args[0].lower().lstrip("#")
    else:
        # Hashtag trigger
        note_name = message.text.lstrip("#").lower().split()[0]

    row = await db.fetchrow(
        "SELECT value, msgtype, file_id, has_buttons FROM notes WHERE chat_id = $1 AND name = $2",
        chat.id, note_name,
    )

    if not row:
        await message.reply_text(f"Note <code>{note_name}</code> not found.", parse_mode=ParseMode.HTML)
        return

    # Get buttons if any
    keyboard = None
    if row["has_buttons"]:
        buttons = await db.fetch(
            "SELECT button_name, button_url, same_line FROM note_buttons WHERE chat_id = $1 AND note_name = $2",
            chat.id, note_name,
        )
        buttons_data = [
            {"name": b["button_name"], "url": b["button_url"], "same_line": b["same_line"]}
            for b in buttons
        ]
        keyboard = InlineKeyboardMarkup(build_keyboard(buttons_data)) if buttons_data else None

    await send_note(message, row, keyboard)


async def send_note(message, note_data: dict, keyboard=None) -> None:
    """Send a note with appropriate media type."""
    text = note_data["value"]
    msgtype = note_data["msgtype"]
    file_id = note_data["file_id"]

    try:
        if msgtype == TEXT or not file_id:
            await message.reply_text(
                text or "Empty note.",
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
        logger.error("Failed to send note: %s", e)


async def list_notes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all notes. Usage: /notes"""
    chat = update.effective_chat
    message = update.effective_message

    rows = await db.fetch("SELECT name FROM notes WHERE chat_id = $1 ORDER BY name", chat.id)
    if not rows:
        await message.reply_text("No notes in this chat.")
        return

    note_list = [f"  - <code>#{row['name']}</code>" for row in rows]
    text = f"<b>Notes in {chat.title}:</b>\n" + "\n".join(note_list)
    text += "\n\nUse <code>/get notename</code> or <code>#notename</code> to get a note."
    await message.reply_text(text, parse_mode=ParseMode.HTML)


@admin_required
async def clear_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete a note. Usage: /clear <name>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /clear <notename>")
        return

    note_name = args[0].lower().lstrip("#")

    # Delete buttons first
    await db.execute(
        "DELETE FROM note_buttons WHERE chat_id = $1 AND note_name = $2",
        chat.id, note_name,
    )

    result = await db.execute(
        "DELETE FROM notes WHERE chat_id = $1 AND name = $2",
        chat.id, note_name,
    )

    if result == "DELETE 0":
        await message.reply_text("That note doesn't exist.")
    else:
        await message.reply_text(
            f"Note <code>{note_name}</code> deleted.",
            parse_mode=ParseMode.HTML,
        )


@admin_required
async def clear_all_notes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete all notes. Usage: /clearall"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute("DELETE FROM note_buttons WHERE chat_id = $1", chat.id)
    await db.execute("DELETE FROM notes WHERE chat_id = $1", chat.id)
    await message.reply_text("All notes have been deleted.")


async def hashtag_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle #notename hashtag triggers."""
    message = update.effective_message
    if not message or not message.text:
        return

    if message.text.startswith("#"):
        # Treat it as a note fetch
        await get_note(update, context)


def setup(app) -> None:
    """Register notes module handlers."""
    app.add_handler(CommandHandler("save", save_note))
    app.add_handler(CommandHandler("get", get_note))
    app.add_handler(CommandHandler("notes", list_notes))
    app.add_handler(CommandHandler("clear", clear_note))
    app.add_handler(CommandHandler("clearall", clear_all_notes))
    app.add_handler(
        MessageHandler(filters.Regex(r"^#[^\s]+") & filters.ChatType.GROUPS, hashtag_handler),
        group=14,
    )
