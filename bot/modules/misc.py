"""
Misc module - utility commands.
Mirrors Rose's /id, /info, /ping, /start, /help, /markdownhelp, /donate commands.
"""

import logging
import time

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler

from bot.config import config
from bot.helpers.message_utils import mention_html
from bot.database import db

logger = logging.getLogger(__name__)

HELP_TEXT = """
<b>overMod - Group Management Bot</b>
Made by @{owner}

Here's what I can do:

<b>Admin Commands:</b>
/ban - Ban a user
/tban - Temporarily ban a user
/unban - Unban a user
/kick - Kick a user
/mute - Mute a user
/tmute - Temporarily mute a user
/unmute - Unmute a user
/promote - Promote a user to admin
/demote - Demote an admin
/adminlist - List all admins
/invitelink - Get invite link
/title - Set admin title

<b>Anti-Flood:</b>
/setflood - Set flood limit
/flood - View flood settings
/setfloodmode - Set flood action

<b>Blacklists:</b>
/addblacklist - Add blacklisted word
/unblacklist - Remove blacklisted word
/blacklist - View blacklist
/blacklistmode - Set blacklist action

<b>Connections:</b>
/connect - Connect to a group from PM
/disconnect - Disconnect from group
/connection - View connection

<b>Disabled Commands:</b>
/disable - Disable a command
/enable - Enable a command
/disabled - View disabled commands
/enableall - Enable all commands

<b>Federations:</b>
/newfed - Create federation
/delfed - Delete federation
/fedinfo - Federation info
/joinfed - Join a federation
/leavefed - Leave federation
/fban - Federation ban
/unfban - Federation unban
/fpromote - Promote fed admin
/fdemote - Demote fed admin
/fedadmins - List fed admins
/chatfed - Show chat's federation

<b>Filters:</b>
/filter - Add a filter
/stop - Remove a filter
/filters - List all filters

<b>Greetings:</b>
/welcome - Toggle welcome
/setwelcome - Set welcome message
/resetwelcome - Reset welcome
/goodbye - Toggle goodbye
/setgoodbye - Set goodbye message
/resetgoodbye - Reset goodbye
/cleanwelcome - Clean old welcome
/welcomemute - Mute new members

<b>Locks:</b>
/lock - Lock a message type
/unlock - Unlock a message type
/locks - View lock settings
/locktypes - List lock types

<b>Log Channel:</b>
/logchannel - View log channel
/setlog - Set log channel
/unsetlog - Remove log channel

<b>Notes:</b>
/save - Save a note
/get - Get a note
/clear - Delete a note
/notes - List all notes
/clearall - Delete all notes

<b>Pins:</b>
/pin - Pin a message
/unpin - Unpin a message
/unpinall - Unpin all messages
/pinned - Get pinned message
/antichannelpin - Anti channel pin
/cleanlinked - Clean linked pins

<b>Purge:</b>
/purge - Purge messages
/del - Delete a message

<b>Reports:</b>
/report - Report a user
/reports - Toggle reporting

<b>Rules:</b>
/rules - View rules
/setrules - Set rules
/clearrules - Clear rules

<b>Stickers:</b>
/stickerban - Blacklist a sticker
/unstickerban - Remove sticker from blacklist
/stickerbans - List banned stickers

<b>Warns:</b>
/warn - Warn a user
/warns - View warnings
/resetwarn - Reset warnings
/resetallwarns - Reset all warnings
/warnlimit - Set warn limit
/warnmode - Set warn action

<b>Misc:</b>
/id - Get user/chat ID
/info - Get user info
/ping - Check bot latency
/help - Show this help message
"""


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    user = update.effective_user
    message = update.effective_message

    if update.effective_chat.type != ChatType.PRIVATE:
        await message.reply_text("I'm alive! PM me for help.")
        return

    keyboard = [
        [
            InlineKeyboardButton("Help", callback_data="help_main"),
            InlineKeyboardButton("Add to group", url=f"https://t.me/{config.BOT_USERNAME}?startgroup=true"),
        ],
    ]
    if config.SUPPORT_CHAT:
        keyboard.append([InlineKeyboardButton("Support", url=f"https://t.me/{config.SUPPORT_CHAT}")])

    await message.reply_text(
        f"Hi {mention_html(user.id, user.first_name)}! I'm <b>{config.BOT_NAME}</b>, "
        f"a group management bot made by @{config.OWNER_USERNAME}.\n\n"
        "Use /help to see what I can do, or add me to your group!",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show help message. Usage: /help"""
    message = update.effective_message

    if update.effective_chat.type != ChatType.PRIVATE:
        keyboard = [[InlineKeyboardButton("Help", url=f"https://t.me/{config.BOT_USERNAME}?start=help")]]
        await message.reply_text(
            "PM me for help!",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    await message.reply_text(
        HELP_TEXT.format(owner=config.OWNER_USERNAME),
        parse_mode=ParseMode.HTML,
    )


async def help_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle help callback queries."""
    query = update.callback_query
    await query.answer()

    if query.data == "help_main":
        await query.edit_message_text(
            HELP_TEXT.format(owner=config.OWNER_USERNAME),
            parse_mode=ParseMode.HTML,
        )


async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get user/chat ID. Usage: /id [reply]"""
    chat = update.effective_chat
    message = update.effective_message
    user = update.effective_user

    text = ""

    if message.reply_to_message:
        replied_user = message.reply_to_message.from_user
        text += f"Replied user's ID: <code>{replied_user.id}</code>\n"
        if message.reply_to_message.forward_from:
            text += f"Forwarded from: <code>{message.reply_to_message.forward_from.id}</code>\n"

    text += f"Your ID: <code>{user.id}</code>\n"

    if chat.type != ChatType.PRIVATE:
        text += f"Chat ID: <code>{chat.id}</code>"

    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def user_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get user info. Usage: /info [user]"""
    message = update.effective_message

    user_id = None
    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
    elif context.args:
        arg = context.args[0]
        if arg.isdigit():
            user_id = int(arg)
        elif arg.startswith("@"):
            row = await db.fetchrow(
                "SELECT user_id FROM users WHERE username = $1", arg.lstrip("@")
            )
            if row:
                user_id = row["user_id"]
    else:
        user_id = update.effective_user.id

    if not user_id:
        await message.reply_text("Could not find that user.")
        return

    try:
        user = await context.bot.get_chat(user_id)
    except Exception:
        await message.reply_text("Could not get info for that user.")
        return

    text = f"<b>User info:</b>\n"
    text += f"  ID: <code>{user.id}</code>\n"
    text += f"  First name: {user.first_name or 'N/A'}\n"
    if user.last_name:
        text += f"  Last name: {user.last_name}\n"
    if user.username:
        text += f"  Username: @{user.username}\n"

    user_mention = mention_html(user.id, user.first_name or "User")
    text += f"  Link: {user_mention}\n"

    # Check number of chats we've seen them in
    chat_count = await db.fetchval(
        "SELECT COUNT(*) FROM chat_members WHERE user_id = $1", user_id
    )
    text += f"  Seen in {chat_count} chats\n"

    # Check warns
    chat = update.effective_chat
    if chat.type != ChatType.PRIVATE:
        warn_count = await db.fetchval(
            "SELECT COUNT(*) FROM warns WHERE chat_id = $1 AND user_id = $2",
            chat.id, user_id,
        )
        text += f"  Warnings: {warn_count}\n"

    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def ping_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check bot latency. Usage: /ping"""
    start = time.time()
    msg = await update.effective_message.reply_text("Pong!")
    elapsed = round((time.time() - start) * 1000, 2)
    await msg.edit_text(f"Pong! {elapsed}ms")


async def markdown_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show markdown formatting help. Usage: /markdownhelp"""
    message = update.effective_message

    text = (
        "<b>Markdown/Formatting Help:</b>\n\n"
        "You can use these HTML tags in messages:\n"
        "  <code>&lt;b&gt;bold&lt;/b&gt;</code> - <b>bold</b>\n"
        "  <code>&lt;i&gt;italic&lt;/i&gt;</code> - <i>italic</i>\n"
        "  <code>&lt;code&gt;monospace&lt;/code&gt;</code> - <code>monospace</code>\n"
        "  <code>&lt;a href='url'&gt;link&lt;/a&gt;</code> - link\n\n"
        "<b>Button syntax (for notes/filters/welcome):</b>\n"
        "  [Button Text](buttonurl://example.com)\n"
        "  [Same Row](buttonurl://example.com:same)\n\n"
        "<b>Welcome placeholders:</b>\n"
        "  {first} - First name\n"
        "  {last} - Last name\n"
        "  {fullname} - Full name\n"
        "  {username} - Username\n"
        "  {mention} - Mention link\n"
        "  {count} - Member count\n"
        "  {chatname} - Chat name\n"
        "  {id} - User ID"
    )

    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show bot statistics (sudo only). Usage: /stats"""
    user = update.effective_user
    message = update.effective_message

    if user.id not in config.SUDO_USERS:
        return

    user_count = await db.fetchval("SELECT COUNT(*) FROM users")
    chat_count = await db.fetchval("SELECT COUNT(*) FROM chats")
    fed_count = await db.fetchval("SELECT COUNT(*) FROM federations")

    text = (
        f"<b>Bot Statistics:</b>\n"
        f"  Users: {user_count}\n"
        f"  Chats: {chat_count}\n"
        f"  Federations: {fed_count}\n"
    )

    await message.reply_text(text, parse_mode=ParseMode.HTML)


def setup(app) -> None:
    """Register misc module handlers."""
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(help_callback, pattern=r"^help_"))
    app.add_handler(CommandHandler("id", get_id))
    app.add_handler(CommandHandler("info", user_info))
    app.add_handler(CommandHandler("ping", ping_cmd))
    app.add_handler(CommandHandler("markdownhelp", markdown_help))
    app.add_handler(CommandHandler("stats", stats_cmd))
