"""
Reports module - allow users to report rule-breakers to admins.
Mirrors Rose's /report, /reports commands.
"""

import logging

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin
from bot.helpers.message_utils import mention_html
from bot.database import db

logger = logging.getLogger(__name__)


@admin_required
async def toggle_reports(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toggle user reporting. Usage: /reports [on|off]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        row = await db.fetchrow(
            "SELECT reports_enabled FROM report_settings WHERE chat_id = $1", chat.id
        )
        enabled = row["reports_enabled"] if row else True
        status = "enabled" if enabled else "disabled"
        await message.reply_text(f"User reports are {status}.")
        return

    value = args[0].lower()
    if value in ("on", "yes", "true", "1"):
        enabled = True
    elif value in ("off", "no", "false", "0"):
        enabled = False
    else:
        await message.reply_text("Usage: /reports [on|off]")
        return

    await db.execute(
        """INSERT INTO report_settings (chat_id, reports_enabled) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET reports_enabled = $2""",
        chat.id, enabled,
    )

    status = "enabled" if enabled else "disabled"
    await message.reply_text(f"User reports {status}.")


async def report_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Report a user to admins. Usage: /report (reply to offending message) or @admin"""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if chat.type == ChatType.PRIVATE:
        return

    # Check if reporting is enabled
    row = await db.fetchrow(
        "SELECT reports_enabled FROM report_settings WHERE chat_id = $1", chat.id
    )
    if row and not row["reports_enabled"]:
        return

    # Don't let admins report
    if await is_user_admin(update, context, user.id):
        await message.reply_text("Admins don't need to report, they can act directly.")
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a message to report the user.")
        return

    reported_user = message.reply_to_message.from_user
    if reported_user.id == user.id:
        await message.reply_text("You can't report yourself.")
        return

    if await is_user_admin(update, context, reported_user.id):
        await message.reply_text("You can't report an admin.")
        return

    reporter_mention = mention_html(user.id, user.full_name)
    reported_mention = mention_html(reported_user.id, reported_user.full_name)

    # Notify admins
    admins = await chat.get_administrators()
    admin_tags = " ".join(
        mention_html(admin.user.id, "\u200b")
        for admin in admins
        if not admin.user.is_bot
    )

    text = (
        f"Reported {reported_mention} to the admins!\n"
        f"Reporter: {reporter_mention}\n"
        f"{admin_tags}"
    )

    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def report_at_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle @admin mentions as reports."""
    await report_user(update, context)


def setup(app) -> None:
    """Register reports module handlers."""
    app.add_handler(CommandHandler("reports", toggle_reports))
    app.add_handler(CommandHandler("report", report_user))
    app.add_handler(
        MessageHandler(filters.Regex(r"(?i)@admin") & filters.ChatType.GROUPS, report_at_admin),
        group=16,
    )
