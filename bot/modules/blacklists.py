"""
Blacklist module - manage blacklisted words/phrases.
Mirrors Rose's /blacklist, /addblacklist, /unblacklist, /blacklistmode commands.
"""

import logging
import re

from telegram import Update, ChatPermissions
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, can_restrict, can_delete
from bot.helpers.message_utils import mention_html
from bot.database import db

logger = logging.getLogger(__name__)


async def get_blacklist_action(chat_id: int) -> str:
    """Get the blacklist action for a chat."""
    row = await db.fetchrow(
        "SELECT blacklist_action FROM blacklist_settings WHERE chat_id = $1", chat_id
    )
    return row["blacklist_action"] if row else "nothing"


@admin_required
async def add_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Add a word to the blacklist. Usage: /addblacklist <trigger>"""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text("Usage: /addblacklist <trigger>")
        return

    trigger = text[1].lower().strip()
    await db.execute(
        """INSERT INTO blacklist (chat_id, trigger) VALUES ($1, $2)
           ON CONFLICT (chat_id, trigger) DO NOTHING""",
        chat.id, trigger,
    )

    await message.reply_text(
        f"Added <code>{trigger}</code> to the blacklist.",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def remove_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove a word from the blacklist. Usage: /unblacklist <trigger>"""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text("Usage: /unblacklist <trigger>")
        return

    trigger = text[1].lower().strip()
    result = await db.execute(
        "DELETE FROM blacklist WHERE chat_id = $1 AND trigger = $2",
        chat.id, trigger,
    )

    if result == "DELETE 0":
        await message.reply_text("That trigger is not in the blacklist.")
    else:
        await message.reply_text(
            f"Removed <code>{trigger}</code> from the blacklist.",
            parse_mode=ParseMode.HTML,
        )


async def list_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show all blacklisted words. Usage: /blacklist"""
    chat = update.effective_chat
    message = update.effective_message

    rows = await db.fetch("SELECT trigger FROM blacklist WHERE chat_id = $1", chat.id)
    if not rows:
        await message.reply_text("No blacklisted words in this chat.")
        return

    triggers = [f"  - <code>{row['trigger']}</code>" for row in rows]
    text = f"<b>Blacklisted words in {chat.title}:</b>\n" + "\n".join(triggers)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


@admin_required
async def set_blacklist_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set blacklist action. Usage: /blacklistmode <off|del|warn|mute|kick|ban>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        action = await get_blacklist_action(chat.id)
        await message.reply_text(f"Current blacklist mode: {action}")
        return

    action = args[0].lower()
    valid_actions = ("off", "nothing", "del", "warn", "mute", "kick", "ban")
    if action not in valid_actions:
        await message.reply_text(f"Invalid mode. Choose from: {', '.join(valid_actions)}")
        return

    if action == "off":
        action = "nothing"

    await db.execute(
        """INSERT INTO blacklist_settings (chat_id, blacklist_action) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET blacklist_action = $2""",
        chat.id, action,
    )

    await message.reply_text(f"Blacklist mode set to: {action}")


async def check_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check incoming messages for blacklisted words."""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if not user or not chat or chat.type == ChatType.PRIVATE:
        return

    if not message or not message.text:
        return

    if await is_user_admin(update, context, user.id):
        return

    rows = await db.fetch("SELECT trigger FROM blacklist WHERE chat_id = $1", chat.id)
    if not rows:
        return

    msg_text = message.text.lower()
    for row in rows:
        trigger = row["trigger"]
        pattern = r"(?:^|\W)" + re.escape(trigger) + r"(?:\W|$)"
        if re.search(pattern, msg_text):
            action = await get_blacklist_action(chat.id)
            await apply_blacklist_action(update, context, action, user.id, trigger)
            break


async def apply_blacklist_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    action: str,
    user_id: int,
    trigger: str,
) -> None:
    """Apply the configured blacklist action."""
    chat = update.effective_chat
    message = update.effective_message
    user_mention = mention_html(user_id, str(user_id))

    try:
        if action == "nothing":
            return

        if action == "del":
            if await can_delete(update, context):
                await message.delete()
            return

        if action == "warn":
            from bot.modules.warns import warn_user_internal
            await warn_user_internal(chat.id, user_id, f"Blacklisted word: {trigger}", context)
            if await can_delete(update, context):
                await message.delete()

        elif action == "mute":
            if await can_restrict(update, context):
                permissions = ChatPermissions(can_send_messages=False)
                await chat.restrict_member(user_id, permissions=permissions)
                await message.reply_text(
                    f"{user_mention} muted for using blacklisted word.",
                    parse_mode=ParseMode.HTML,
                )

        elif action == "kick":
            if await can_restrict(update, context):
                await chat.ban_member(user_id)
                await chat.unban_member(user_id)
                await message.reply_text(
                    f"{user_mention} kicked for using blacklisted word.",
                    parse_mode=ParseMode.HTML,
                )

        elif action == "ban":
            if await can_restrict(update, context):
                await chat.ban_member(user_id)
                await message.reply_text(
                    f"{user_mention} banned for using blacklisted word.",
                    parse_mode=ParseMode.HTML,
                )

    except Exception as e:
        logger.error("Failed to apply blacklist action: %s", e)


def setup(app) -> None:
    """Register blacklist module handlers."""
    app.add_handler(CommandHandler("addblacklist", add_blacklist))
    app.add_handler(CommandHandler("unblacklist", remove_blacklist))
    app.add_handler(CommandHandler("rmblacklist", remove_blacklist))
    app.add_handler(CommandHandler("blacklist", list_blacklist))
    app.add_handler(CommandHandler("blacklistmode", set_blacklist_mode))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, check_blacklist),
        group=11,
    )
