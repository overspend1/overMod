"""
Disabled commands module - disable/enable specific commands per chat.
Mirrors Rose's /disable, /enable, /disabled, /enableall commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.decorators import admin_required
from bot.database import db

logger = logging.getLogger(__name__)

# Commands that cannot be disabled
UNDISABLEABLE = {"disable", "enable", "disabled", "enableall"}


async def is_command_disabled(chat_id: int, command: str) -> bool:
    """Check if a command is disabled in a chat."""
    row = await db.fetchrow(
        "SELECT command FROM disabled WHERE chat_id = $1 AND command = $2",
        chat_id, command,
    )
    return row is not None


@admin_required
async def disable_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Disable a command in this chat. Usage: /disable <command>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /disable <command>")
        return

    command = args[0].lower().lstrip("/")
    if command in UNDISABLEABLE:
        await message.reply_text(f"The command '{command}' cannot be disabled.")
        return

    await db.execute(
        """INSERT INTO disabled (chat_id, command) VALUES ($1, $2)
           ON CONFLICT (chat_id, command) DO NOTHING""",
        chat.id, command,
    )

    await message.reply_text(f"Disabled the <code>{command}</code> command.", parse_mode=ParseMode.HTML)


@admin_required
async def enable_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Enable a disabled command. Usage: /enable <command>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /enable <command>")
        return

    command = args[0].lower().lstrip("/")
    result = await db.execute(
        "DELETE FROM disabled WHERE chat_id = $1 AND command = $2",
        chat.id, command,
    )

    if result == "DELETE 0":
        await message.reply_text("That command wasn't disabled.")
    else:
        await message.reply_text(f"Enabled the <code>{command}</code> command.", parse_mode=ParseMode.HTML)


async def list_disabled(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all disabled commands. Usage: /disabled"""
    chat = update.effective_chat
    message = update.effective_message

    rows = await db.fetch("SELECT command FROM disabled WHERE chat_id = $1", chat.id)
    if not rows:
        await message.reply_text("No commands are disabled in this chat.")
        return

    commands = [f"  - <code>{row['command']}</code>" for row in rows]
    text = f"<b>Disabled commands:</b>\n" + "\n".join(commands)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


@admin_required
async def enable_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Enable all disabled commands. Usage: /enableall"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute("DELETE FROM disabled WHERE chat_id = $1", chat.id)
    await message.reply_text("All commands have been enabled.")


def setup(app) -> None:
    """Register disabled commands module handlers."""
    app.add_handler(CommandHandler("disable", disable_command))
    app.add_handler(CommandHandler("enable", enable_command))
    app.add_handler(CommandHandler("disabled", list_disabled))
    app.add_handler(CommandHandler("enableall", enable_all))
