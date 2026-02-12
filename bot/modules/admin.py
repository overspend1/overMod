"""
Admin module - ban, unban, mute, unmute, kick, promote, demote, adminlist.
Mirrors Rose's /ban, /tban, /unban, /kick, /mute, /tmute, /unmute,
/promote, /demote, /adminlist, /invitelink, /title commands.
"""

import logging
from datetime import datetime, timedelta

from telegram import Update, ChatPermissions
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.chat_status import is_user_admin, is_bot_admin, can_restrict, can_promote
from bot.helpers.decorators import admin_required
from bot.helpers.message_utils import extract_user_and_reason, mention_html, parse_time

logger = logging.getLogger(__name__)


@admin_required
async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ban a user from the chat. Usage: /ban <user> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to restrict users.")
        return

    user_id, reason = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to ban.")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to ban myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't ban an admin.")
        return

    try:
        await chat.ban_member(user_id)
        user_mention = mention_html(user_id, str(user_id))
        text = f"Banned {user_mention}!"
        if reason:
            text += f"\nReason: {reason}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to ban: {e}")


@admin_required
async def temp_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Temporarily ban a user. Usage: /tban <user> <time> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to restrict users.")
        return

    args = context.args or []
    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        time_arg = args[0] if args else None
        reason = " ".join(args[1:]) if len(args) > 1 else None
    elif len(args) >= 2:
        first_arg = args[0]
        user_id = int(first_arg) if first_arg.isdigit() else None
        if not user_id:
            from bot.database import db
            row = await db.fetchrow("SELECT user_id FROM users WHERE username = $1", first_arg.lstrip("@"))
            user_id = row["user_id"] if row else None
        time_arg = args[1] if len(args) > 1 else None
        reason = " ".join(args[2:]) if len(args) > 2 else None
    else:
        await message.reply_text("Usage: /tban <user> <time> [reason]\nExample: /tban @user 1h spam")
        return

    if not user_id:
        await message.reply_text("Could not find the specified user.")
        return

    if not time_arg:
        await message.reply_text("You need to specify a time duration (e.g., 1h, 30m, 1d).")
        return

    seconds = parse_time(time_arg)
    if not seconds:
        await message.reply_text("Invalid time format. Use: 1s, 1m, 1h, 1d, 1w")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to ban myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't ban an admin.")
        return

    try:
        until_date = datetime.now() + timedelta(seconds=seconds)
        await chat.ban_member(user_id, until_date=until_date)
        user_mention = mention_html(user_id, str(user_id))
        text = f"Temporarily banned {user_mention} for {time_arg}!"
        if reason:
            text += f"\nReason: {reason}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to temp ban: {e}")


@admin_required
async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unban a user. Usage: /unban <user>"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to unban users.")
        return

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to unban.")
        return

    try:
        await chat.unban_member(user_id)
        user_mention = mention_html(user_id, str(user_id))
        await message.reply_text(f"Unbanned {user_mention}!", parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to unban: {e}")


@admin_required
async def kick_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Kick a user (ban + immediate unban). Usage: /kick <user> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to kick users.")
        return

    user_id, reason = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to kick.")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to kick myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't kick an admin.")
        return

    try:
        await chat.ban_member(user_id)
        await chat.unban_member(user_id)
        user_mention = mention_html(user_id, str(user_id))
        text = f"Kicked {user_mention}!"
        if reason:
            text += f"\nReason: {reason}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to kick: {e}")


@admin_required
async def mute_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mute a user. Usage: /mute <user> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to mute users.")
        return

    user_id, reason = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to mute.")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to mute myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't mute an admin.")
        return

    try:
        permissions = ChatPermissions(can_send_messages=False)
        await chat.restrict_member(user_id, permissions=permissions)
        user_mention = mention_html(user_id, str(user_id))
        text = f"Muted {user_mention}!"
        if reason:
            text += f"\nReason: {reason}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to mute: {e}")


@admin_required
async def temp_mute(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Temporarily mute a user. Usage: /tmute <user> <time> [reason]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to mute users.")
        return

    args = context.args or []
    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        time_arg = args[0] if args else None
        reason = " ".join(args[1:]) if len(args) > 1 else None
    elif len(args) >= 2:
        first_arg = args[0]
        user_id = int(first_arg) if first_arg.isdigit() else None
        time_arg = args[1]
        reason = " ".join(args[2:]) if len(args) > 2 else None
    else:
        await message.reply_text("Usage: /tmute <user> <time> [reason]")
        return

    if not user_id:
        await message.reply_text("Could not find the specified user.")
        return

    if not time_arg:
        await message.reply_text("You need to specify a time duration.")
        return

    seconds = parse_time(time_arg)
    if not seconds:
        await message.reply_text("Invalid time format. Use: 1s, 1m, 1h, 1d, 1w")
        return

    if user_id == context.bot.id:
        await message.reply_text("I'm not going to mute myself.")
        return

    if await is_user_admin(update, context, user_id):
        await message.reply_text("I can't mute an admin.")
        return

    try:
        until_date = datetime.now() + timedelta(seconds=seconds)
        permissions = ChatPermissions(can_send_messages=False)
        await chat.restrict_member(user_id, permissions=permissions, until_date=until_date)
        user_mention = mention_html(user_id, str(user_id))
        text = f"Temporarily muted {user_mention} for {time_arg}!"
        if reason:
            text += f"\nReason: {reason}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to temp mute: {e}")


@admin_required
async def unmute_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unmute a user. Usage: /unmute <user>"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_restrict(update, context):
        await message.reply_text("I don't have permission to unmute users.")
        return

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to unmute.")
        return

    try:
        permissions = ChatPermissions(
            can_send_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_send_polls=True,
            can_invite_users=True,
        )
        await chat.restrict_member(user_id, permissions=permissions)
        user_mention = mention_html(user_id, str(user_id))
        await message.reply_text(f"Unmuted {user_mention}!", parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to unmute: {e}")


@admin_required
async def promote_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Promote a user to admin. Usage: /promote <user> [title]"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_promote(update, context):
        await message.reply_text("I don't have permission to promote users.")
        return

    user_id, title = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to promote.")
        return

    try:
        await chat.promote_member(
            user_id,
            can_change_info=True,
            can_delete_messages=True,
            can_invite_users=True,
            can_restrict_members=True,
            can_pin_messages=True,
            can_manage_video_chats=True,
        )
        if title:
            await context.bot.set_chat_administrator_custom_title(chat.id, user_id, title[:16])

        user_mention = mention_html(user_id, str(user_id))
        text = f"Promoted {user_mention}!"
        if title:
            text += f"\nTitle: {title[:16]}"
        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to promote: {e}")


@admin_required
async def demote_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Demote an admin. Usage: /demote <user>"""
    chat = update.effective_chat
    message = update.effective_message

    if not await can_promote(update, context):
        await message.reply_text("I don't have permission to demote users.")
        return

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("You need to specify a user to demote.")
        return

    try:
        await chat.promote_member(
            user_id,
            can_change_info=False,
            can_delete_messages=False,
            can_invite_users=False,
            can_restrict_members=False,
            can_pin_messages=False,
            can_promote_members=False,
            can_manage_video_chats=False,
        )
        user_mention = mention_html(user_id, str(user_id))
        await message.reply_text(f"Demoted {user_mention}!", parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to demote: {e}")


@admin_required
async def admin_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all admins in the chat. Usage: /adminlist"""
    chat = update.effective_chat
    message = update.effective_message

    try:
        admins = await chat.get_administrators()
        creator = []
        admin_list_text = []

        for admin in admins:
            user = admin.user
            if user.is_bot:
                continue
            name = user.full_name
            if admin.status == "creator":
                creator.append(f"  Creator: {mention_html(user.id, name)}")
            else:
                admin_list_text.append(f"  - {mention_html(user.id, name)}")

        text = f"<b>Admins in {chat.title}:</b>\n"
        if creator:
            text += "\n".join(creator) + "\n\n"
        if admin_list_text:
            text += "\n".join(admin_list_text)
        else:
            text += "  No admins found."

        await message.reply_text(text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(f"Failed to get admin list: {e}")


@admin_required
async def invite_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get the invite link for the chat. Usage: /invitelink"""
    chat = update.effective_chat
    message = update.effective_message

    try:
        link = await chat.export_invite_link()
        await message.reply_text(f"Invite link:\n{link}")
    except Exception as e:
        await message.reply_text(f"Failed to get invite link: {e}")


@admin_required
async def set_title(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set a custom admin title. Usage: /title <user> <title>"""
    chat = update.effective_chat
    message = update.effective_message

    user_id, title = await extract_user_and_reason(update, context)
    if not user_id or not title:
        await message.reply_text("Usage: /title <user> <title>")
        return

    try:
        await context.bot.set_chat_administrator_custom_title(chat.id, user_id, title[:16])
        user_mention = mention_html(user_id, str(user_id))
        await message.reply_text(
            f"Set {user_mention}'s admin title to: {title[:16]}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(f"Failed to set title: {e}")


def setup(app) -> None:
    """Register admin module handlers."""
    app.add_handler(CommandHandler("ban", ban_user))
    app.add_handler(CommandHandler("tban", temp_ban))
    app.add_handler(CommandHandler("unban", unban_user))
    app.add_handler(CommandHandler("kick", kick_user))
    app.add_handler(CommandHandler("mute", mute_user))
    app.add_handler(CommandHandler("tmute", temp_mute))
    app.add_handler(CommandHandler("unmute", unmute_user))
    app.add_handler(CommandHandler("promote", promote_user))
    app.add_handler(CommandHandler("demote", demote_user))
    app.add_handler(CommandHandler("adminlist", admin_list))
    app.add_handler(CommandHandler("invitelink", invite_link))
    app.add_handler(CommandHandler("title", set_title))
