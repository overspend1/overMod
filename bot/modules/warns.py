"""
Warns module - warning system with limits and actions.
Mirrors Rose's /warn, /warns, /resetwarn, /resetallwarns,
/warnlimit, /warnmode commands.
"""

import logging

from telegram import Update, ChatPermissions
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, can_restrict
from bot.helpers.message_utils import extract_user_and_reason, mention_html
from bot.database import db

logger = logging.getLogger(__name__)


async def get_warn_settings(chat_id: int) -> tuple[int, bool]:
    """Get warn limit and soft_warn for a chat."""
    row = await db.fetchrow(
        "SELECT warn_limit, soft_warn FROM warn_settings WHERE chat_id = $1", chat_id
    )
    if row:
        return row["warn_limit"], row["soft_warn"]
    return 3, False


async def warn_user_internal(
    chat_id: int, user_id: int, reason: str | None, context
) -> tuple[int, int]:
    """
    Internal function to warn a user. Returns (current_warns, warn_limit).
    Used by other modules (antiflood, blacklist).
    """
    await db.execute(
        "INSERT INTO warns (chat_id, user_id, reason) VALUES ($1, $2, $3)",
        chat_id, user_id, reason,
    )

    warn_count = await db.fetchval(
        "SELECT COUNT(*) FROM warns WHERE chat_id = $1 AND user_id = $2",
        chat_id, user_id,
    )
    warn_limit, soft_warn = await get_warn_settings(chat_id)

    if warn_count >= warn_limit:
        # Reset warns
        await db.execute(
            "DELETE FROM warns WHERE chat_id = $1 AND user_id = $2",
            chat_id, user_id,
        )
        # Apply action
        try:
            if soft_warn:
                # Kick (ban + unban)
                await context.bot.ban_chat_member(chat_id, user_id)
                await context.bot.unban_chat_member(chat_id, user_id)
            else:
                # Ban
                await context.bot.ban_chat_member(chat_id, user_id)
        except Exception as e:
            logger.error("Failed to apply warn action: %s", e)

    return warn_count, warn_limit


@admin_required
async def warn_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Warn a user. Usage: /warn <user> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to restrict users.")
        return

    user_id, reason = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to warn.")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to warn myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't warn an admin.")
        return

    warn_count, warn_limit = await warn_user_internal(chat.id, user_id, reason, context)
    user_mention = mention_html(user_id, str(user_id))

    if warn_count >= warn_limit:
        _, soft_warn = await get_warn_settings(chat.id)
        action = "kicked" if soft_warn else "banned"
        text = f"{user_mention} has been {action}! ({warn_count}/{warn_limit} warnings)"
    else:
        text = f"Warned {user_mention}! ({warn_count}/{warn_limit})"
        if reason:
            text += f"\nReason: {reason}"

    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def show_warns(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show warnings for a user. Usage: /warns <user>"""
    chat = update.effective_chat
    message = update.effective_message

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        user_id = update.effective_user.id

    warns = await db.fetch(
        "SELECT reason FROM warns WHERE chat_id = $1 AND user_id = $2 ORDER BY id",
        chat.id, user_id,
    )

    if not warns:
        await message.reply_text("This user has no warnings.")
        return

    warn_limit, _ = await get_warn_settings(chat.id)
    user_mention = mention_html(user_id, str(user_id))

    text = f"<b>Warnings for {user_mention}:</b> ({len(warns)}/{warn_limit})\n"
    for i, warn in enumerate(warns, 1):
        reason = warn["reason"] or "No reason"
        text += f"  {i}. {reason}\n"

    await message.reply_text(text, parse_mode=ParseMode.HTML)


@admin_required
async def reset_warns(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset warnings for a user. Usage: /resetwarn <user>"""
    chat = update.effective_chat
    message = update.effective_message

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user.")
        return

    await db.execute(
        "DELETE FROM warns WHERE chat_id = $1 AND user_id = $2",
        chat.id, user_id,
    )

    user_mention = mention_html(user_id, str(user_id))
    await message.reply_text(
        f"Warnings reset for {user_mention}.",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def reset_all_warns(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset all warnings in the chat. Usage: /resetallwarns"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute("DELETE FROM warns WHERE chat_id = $1", chat.id)
    await message.reply_text("All warnings have been reset.")


@admin_required
async def set_warn_limit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the warn limit. Usage: /warnlimit <number>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        limit, _ = await get_warn_settings(chat.id)
        await message.reply_text(f"Current warn limit: {limit}")
        return

    try:
        limit = int(args[0])
        if limit < 1:
            raise ValueError
    except ValueError:
        await message.reply_text("Warn limit must be a positive number.")
        return

    await db.execute(
        """INSERT INTO warn_settings (chat_id, warn_limit) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET warn_limit = $2""",
        chat.id, limit,
    )

    await message.reply_text(f"Warn limit set to {limit}.")


@admin_required
async def set_warn_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set warn action. Usage: /warnmode <ban|kick|mute>"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        _, soft_warn = await get_warn_settings(chat.id)
        mode = "kick" if soft_warn else "ban"
        await message.reply_text(f"Current warn mode: {mode}")
        return

    mode = args[0].lower()
    if mode == "ban":
        soft = False
    elif mode in ("kick", "soft"):
        soft = True
    else:
        await message.reply_text("Usage: /warnmode <ban|kick>")
        return

    await db.execute(
        """INSERT INTO warn_settings (chat_id, soft_warn) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET soft_warn = $2""",
        chat.id, soft,
    )

    await message.reply_text(f"Warn mode set to: {'kick' if soft else 'ban'}")


def setup(app) -> None:
    """Register warns module handlers."""
    app.add_handler(CommandHandler("warn", warn_user))
    app.add_handler(CommandHandler("warns", show_warns))
    app.add_handler(CommandHandler("resetwarn", reset_warns))
    app.add_handler(CommandHandler("resetallwarns", reset_all_warns))
    app.add_handler(CommandHandler("warnlimit", set_warn_limit))
    app.add_handler(CommandHandler("warnmode", set_warn_mode))
