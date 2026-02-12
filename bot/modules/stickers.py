"""
Stickers module - blacklist specific sticker packs or stickers.
Mirrors Rose's sticker blacklist functionality.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, can_delete
from bot.database import db

logger = logging.getLogger(__name__)


@admin_required
async def sticker_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Blacklist a sticker. Usage: /stickerban (reply to sticker) or /stickerban <pack_name>"""
    chat = update.effective_chat
    message = update.effective_message

    trigger = None

    if message.reply_to_message and message.reply_to_message.sticker:
        sticker = message.reply_to_message.sticker
        trigger = sticker.set_name or sticker.file_unique_id
    elif context.args:
        trigger = context.args[0]

    if not trigger:
        await message.reply_text(
            "Reply to a sticker or provide a sticker pack name.\n"
            "Usage: /stickerban (reply) or /stickerban <pack_name>"
        )
        return

    await db.execute(
        """INSERT INTO sticker_blacklist (chat_id, trigger) VALUES ($1, $2)
           ON CONFLICT (chat_id, trigger) DO NOTHING""",
        chat.id, trigger,
    )

    await message.reply_text(
        f"Sticker <code>{trigger}</code> blacklisted!",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def sticker_unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove a sticker from blacklist. Usage: /unstickerban (reply) or /unstickerban <pack_name>"""
    chat = update.effective_chat
    message = update.effective_message

    trigger = None

    if message.reply_to_message and message.reply_to_message.sticker:
        sticker = message.reply_to_message.sticker
        trigger = sticker.set_name or sticker.file_unique_id
    elif context.args:
        trigger = context.args[0]

    if not trigger:
        await message.reply_text("Reply to a sticker or provide a sticker pack name.")
        return

    result = await db.execute(
        "DELETE FROM sticker_blacklist WHERE chat_id = $1 AND trigger = $2",
        chat.id, trigger,
    )

    if result == "DELETE 0":
        await message.reply_text("That sticker is not blacklisted.")
    else:
        await message.reply_text(
            f"Sticker <code>{trigger}</code> removed from blacklist.",
            parse_mode=ParseMode.HTML,
        )


async def sticker_bans_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all blacklisted stickers. Usage: /stickerbans"""
    chat = update.effective_chat
    message = update.effective_message

    rows = await db.fetch(
        "SELECT trigger FROM sticker_blacklist WHERE chat_id = $1", chat.id
    )
    if not rows:
        await message.reply_text("No stickers blacklisted in this chat.")
        return

    sticker_list = [f"  - <code>{row['trigger']}</code>" for row in rows]
    text = f"<b>Blacklisted stickers:</b>\n" + "\n".join(sticker_list)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def check_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check incoming stickers against blacklist."""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if not user or not chat or chat.type == ChatType.PRIVATE:
        return

    if not message or not message.sticker:
        return

    if await is_user_admin(update, context, user.id):
        return

    sticker = message.sticker
    triggers = []
    if sticker.set_name:
        triggers.append(sticker.set_name)
    triggers.append(sticker.file_unique_id)

    for trigger in triggers:
        row = await db.fetchrow(
            "SELECT trigger FROM sticker_blacklist WHERE chat_id = $1 AND trigger = $2",
            chat.id, trigger,
        )
        if row:
            if await can_delete(update, context):
                try:
                    await message.delete()
                except Exception:
                    pass
            return


def setup(app) -> None:
    """Register stickers module handlers."""
    app.add_handler(CommandHandler("stickerban", sticker_ban))
    app.add_handler(CommandHandler("unstickerban", sticker_unban))
    app.add_handler(CommandHandler("stickerbans", sticker_bans_list))
    app.add_handler(
        MessageHandler(filters.Sticker.ALL & filters.ChatType.GROUPS, check_sticker),
        group=17,
    )
