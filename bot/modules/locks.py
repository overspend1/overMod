"""
Locks module - lock specific message types in a chat.
Mirrors Rose's /lock, /unlock, /locks, /locktypes commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, can_delete
from bot.database import db

logger = logging.getLogger(__name__)

LOCK_TYPES = {
    "audio": "lock_audio",
    "video": "lock_video",
    "photo": "lock_photo",
    "document": "lock_document",
    "sticker": "lock_sticker",
    "gif": "lock_gif",
    "url": "lock_url",
    "bot": "lock_bot",
    "forward": "lock_forward",
    "game": "lock_game",
    "location": "lock_location",
    "voice": "lock_voice",
    "contact": "lock_contact",
    "inline": "lock_inline",
}


async def get_locks(chat_id: int) -> dict:
    """Get all lock settings for a chat."""
    row = await db.fetchrow("SELECT * FROM locks WHERE chat_id = $1", chat_id)
    if row:
        return dict(row)
    return {f"lock_{k}": False for k in LOCK_TYPES}


@admin_required
async def lock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Lock a message type. Usage: /lock <type>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text(
            f"Usage: /lock <type>\nAvailable types: {', '.join(LOCK_TYPES.keys())}"
        )
        return

    lock_type = args[0].lower()
    if lock_type == "all":
        # Lock everything
        columns = ", ".join(f"{col} = TRUE" for col in LOCK_TYPES.values())
        await db.execute(
            f"""INSERT INTO locks (chat_id, {', '.join(LOCK_TYPES.values())})
                VALUES ($1, {', '.join(['TRUE'] * len(LOCK_TYPES))})
                ON CONFLICT (chat_id) DO UPDATE SET {columns}""",
            chat.id,
        )
        await message.reply_text("Locked all message types.")
        return

    if lock_type not in LOCK_TYPES:
        await message.reply_text(
            f"Unknown lock type: {lock_type}\nAvailable: {', '.join(LOCK_TYPES.keys())}"
        )
        return

    column = LOCK_TYPES[lock_type]
    await db.execute(
        f"""INSERT INTO locks (chat_id, {column}) VALUES ($1, TRUE)
            ON CONFLICT (chat_id) DO UPDATE SET {column} = TRUE""",
        chat.id,
    )
    await message.reply_text(f"Locked <code>{lock_type}</code>.", parse_mode=ParseMode.HTML)


@admin_required
async def unlock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unlock a message type. Usage: /unlock <type>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text(
            f"Usage: /unlock <type>\nAvailable types: {', '.join(LOCK_TYPES.keys())}"
        )
        return

    lock_type = args[0].lower()
    if lock_type == "all":
        columns = ", ".join(f"{col} = FALSE" for col in LOCK_TYPES.values())
        await db.execute(
            f"""INSERT INTO locks (chat_id, {', '.join(LOCK_TYPES.values())})
                VALUES ($1, {', '.join(['FALSE'] * len(LOCK_TYPES))})
                ON CONFLICT (chat_id) DO UPDATE SET {columns}""",
            chat.id,
        )
        await message.reply_text("Unlocked all message types.")
        return

    if lock_type not in LOCK_TYPES:
        await message.reply_text(
            f"Unknown lock type: {lock_type}\nAvailable: {', '.join(LOCK_TYPES.keys())}"
        )
        return

    column = LOCK_TYPES[lock_type]
    await db.execute(
        f"""INSERT INTO locks (chat_id, {column}) VALUES ($1, FALSE)
            ON CONFLICT (chat_id) DO UPDATE SET {column} = FALSE""",
        chat.id,
    )
    await message.reply_text(f"Unlocked <code>{lock_type}</code>.", parse_mode=ParseMode.HTML)


async def locks_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current lock settings. Usage: /locks"""
    chat = update.effective_chat
    message = update.effective_message

    locks = await get_locks(chat.id)
    lines = []
    for lock_name, column in LOCK_TYPES.items():
        status = "Locked" if locks.get(column, False) else "Unlocked"
        emoji = "🔒" if locks.get(column, False) else "🔓"
        lines.append(f"  {emoji} {lock_name}: {status}")

    text = f"<b>Lock settings for {chat.title}:</b>\n" + "\n".join(lines)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def lock_types(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List available lock types. Usage: /locktypes"""
    message = update.effective_message
    types = "\n".join(f"  - {t}" for t in LOCK_TYPES.keys())
    await message.reply_text(f"<b>Available lock types:</b>\n{types}\n  - all", parse_mode=ParseMode.HTML)


async def check_locks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check incoming messages against lock settings."""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if not user or not chat or chat.type == ChatType.PRIVATE:
        return

    if await is_user_admin(update, context, user.id):
        return

    if not await can_delete(update, context):
        return

    locks = await get_locks(chat.id)
    should_delete = False

    if message.audio and locks.get("lock_audio"):
        should_delete = True
    elif message.video and locks.get("lock_video"):
        should_delete = True
    elif message.photo and locks.get("lock_photo"):
        should_delete = True
    elif message.document and locks.get("lock_document"):
        should_delete = True
    elif message.sticker and locks.get("lock_sticker"):
        should_delete = True
    elif message.animation and locks.get("lock_gif"):
        should_delete = True
    elif message.voice and locks.get("lock_voice"):
        should_delete = True
    elif message.contact and locks.get("lock_contact"):
        should_delete = True
    elif message.location and locks.get("lock_location"):
        should_delete = True
    elif message.game and locks.get("lock_game"):
        should_delete = True
    elif message.forward_date and locks.get("lock_forward"):
        should_delete = True
    elif message.via_bot and locks.get("lock_inline"):
        should_delete = True

    # Check for URLs in text
    if message.entities and locks.get("lock_url"):
        for entity in message.entities:
            if entity.type in ("url", "text_link"):
                should_delete = True
                break

    if should_delete:
        try:
            await message.delete()
        except Exception as e:
            logger.error("Failed to delete locked message: %s", e)


def setup(app) -> None:
    """Register locks module handlers."""
    app.add_handler(CommandHandler("lock", lock_cmd))
    app.add_handler(CommandHandler("unlock", unlock_cmd))
    app.add_handler(CommandHandler("locks", locks_list))
    app.add_handler(CommandHandler("locktypes", lock_types))
    app.add_handler(
        MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, check_locks),
        group=13,
    )
