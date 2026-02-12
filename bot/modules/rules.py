"""
Rules module - set and display group rules.
Mirrors Rose's /rules, /setrules, /clearrules commands.
"""

import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler

from bot.helpers.decorators import admin_required
from bot.database import db
from bot.config import config

logger = logging.getLogger(__name__)


async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the group rules. Usage: /rules"""
    chat = update.effective_chat
    message = update.effective_message

    if chat.type == ChatType.PRIVATE:
        # Check if called with args (from inline button)
        args = context.args
        if args:
            try:
                chat_id = int(args[0])
            except ValueError:
                await message.reply_text("Invalid chat ID.")
                return
        else:
            await message.reply_text("Use this command in a group, or use the rules button.")
            return
    else:
        chat_id = chat.id

    row = await db.fetchrow("SELECT rules FROM rules WHERE chat_id = $1", chat_id)
    if not row or not row["rules"]:
        await message.reply_text("No rules set for this chat.")
        return

    try:
        chat_info = await context.bot.get_chat(chat_id)
        chat_name = chat_info.title
    except Exception:
        chat_name = "this chat"

    await message.reply_text(
        f"<b>Rules for {chat_name}:</b>\n\n{row['rules']}",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def set_rules(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the group rules. Usage: /setrules <rules text>"""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text("Usage: /setrules <rules text>")
        return

    rules_text = text[1]
    await db.execute(
        """INSERT INTO rules (chat_id, rules) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET rules = $2""",
        chat.id, rules_text,
    )

    await message.reply_text("Rules updated!")


@admin_required
async def clear_rules(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clear the group rules. Usage: /clearrules"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute("DELETE FROM rules WHERE chat_id = $1", chat.id)
    await message.reply_text("Rules cleared.")


def setup(app) -> None:
    """Register rules module handlers."""
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("setrules", set_rules))
    app.add_handler(CommandHandler("clearrules", clear_rules))
