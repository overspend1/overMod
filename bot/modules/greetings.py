"""
Greetings module - welcome/goodbye messages.
Mirrors Rose's /welcome, /setwelcome, /resetwelcome, /goodbye,
/setgoodbye, /resetgoodbye, /cleanwelcome, /welcomemute commands.
"""

import logging
from datetime import datetime, timedelta

from telegram import Update, ChatPermissions, InlineKeyboardMarkup
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler, ChatMemberHandler

from bot.helpers.decorators import admin_required
from bot.helpers.string_utils import format_welcome, button_markdown_parser, build_keyboard
from bot.helpers.message_utils import mention_html, parse_time
from bot.database import db

logger = logging.getLogger(__name__)

DEFAULT_WELCOME = "Hey {first}, welcome to {chatname}!"
DEFAULT_GOODBYE = "Nice knowing you, {first}!"


async def get_greetings(chat_id: int) -> dict:
    """Get greeting settings for a chat."""
    row = await db.fetchrow("SELECT * FROM greetings WHERE chat_id = $1", chat_id)
    if row:
        return dict(row)
    return {
        "chat_id": chat_id,
        "welcome_text": DEFAULT_WELCOME,
        "goodbye_text": DEFAULT_GOODBYE,
        "welcome_enabled": True,
        "goodbye_enabled": True,
        "clean_welcome": 0,
        "welcome_mute": False,
        "welcome_mute_time": "0",
    }


async def new_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle new chat members."""
    chat = update.effective_chat
    if not chat or chat.type == ChatType.PRIVATE:
        return

    # ChatMemberHandler provides chat_member update
    chat_member = update.chat_member
    if not chat_member:
        return

    # Check if this is a new member joining
    old_status = chat_member.old_chat_member.status
    new_status = chat_member.new_chat_member.status

    if old_status in ("left", "kicked") and new_status in ("member", "restricted"):
        new_user = chat_member.new_chat_member.user
    else:
        return

    settings = await get_greetings(chat.id)

    if not settings["welcome_enabled"]:
        return

    # Check for fed bans
    fed_row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
    if fed_row:
        ban_row = await db.fetchrow(
            "SELECT reason FROM fed_bans WHERE fed_id = $1 AND user_id = $2",
            fed_row["fed_id"], new_user.id,
        )
        if ban_row:
            try:
                await chat.ban_member(new_user.id)
                reason = ban_row["reason"] or "No reason given"
                await context.bot.send_message(
                    chat.id,
                    f"This user is federation banned.\nReason: {reason}",
                )
            except Exception:
                pass
            return

    # Format welcome message
    welcome_text = settings["welcome_text"]
    text, buttons = button_markdown_parser(welcome_text)

    formatted = format_welcome(
        text,
        first=new_user.first_name or "",
        last=new_user.last_name or "",
        fullname=new_user.full_name or "",
        username=new_user.username or "",
        mention=mention_html(new_user.id, new_user.first_name or "User"),
        count=await context.bot.get_chat_member_count(chat.id),
        chatname=chat.title or "",
        user_id=new_user.id,
    )

    keyboard = InlineKeyboardMarkup(build_keyboard(buttons)) if buttons else None

    try:
        sent_msg = await context.bot.send_message(
            chat.id,
            formatted,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )

        # Clean old welcome message
        if settings["clean_welcome"] and settings["clean_welcome"] != 0:
            try:
                await context.bot.delete_message(chat.id, settings["clean_welcome"])
            except Exception:
                pass
            await db.execute(
                """INSERT INTO greetings (chat_id, clean_welcome) VALUES ($1, $2)
                   ON CONFLICT (chat_id) DO UPDATE SET clean_welcome = $2""",
                chat.id, sent_msg.message_id,
            )

        # Welcome mute
        if settings["welcome_mute"]:
            mute_time = parse_time(settings["welcome_mute_time"])
            permissions = ChatPermissions(can_send_messages=False)
            if mute_time and mute_time > 0:
                until_date = datetime.now() + timedelta(seconds=mute_time)
                await chat.restrict_member(new_user.id, permissions=permissions, until_date=until_date)
            else:
                await chat.restrict_member(new_user.id, permissions=permissions)

    except Exception as e:
        logger.error("Failed to send welcome message: %s", e)


async def left_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle members leaving the chat."""
    chat = update.effective_chat
    if not chat or chat.type == ChatType.PRIVATE:
        return

    chat_member = update.chat_member
    if not chat_member:
        return

    old_status = chat_member.old_chat_member.status
    new_status = chat_member.new_chat_member.status

    if old_status in ("member", "restricted", "administrator") and new_status in ("left", "kicked"):
        left_user = chat_member.new_chat_member.user
    else:
        return

    settings = await get_greetings(chat.id)
    if not settings["goodbye_enabled"]:
        return

    goodbye_text = settings["goodbye_text"]
    text, buttons = button_markdown_parser(goodbye_text)

    formatted = format_welcome(
        text,
        first=left_user.first_name or "",
        last=left_user.last_name or "",
        fullname=left_user.full_name or "",
        username=left_user.username or "",
        mention=mention_html(left_user.id, left_user.first_name or "User"),
        chatname=chat.title or "",
        user_id=left_user.id,
    )

    keyboard = InlineKeyboardMarkup(build_keyboard(buttons)) if buttons else None

    try:
        await context.bot.send_message(
            chat.id,
            formatted,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except Exception as e:
        logger.error("Failed to send goodbye message: %s", e)


@admin_required
async def welcome_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show or toggle welcome messages. Usage: /welcome [on|off|yes|no]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    settings = await get_greetings(chat.id)

    if not args:
        status = "enabled" if settings["welcome_enabled"] else "disabled"
        await message.reply_text(
            f"Welcome messages are {status}.\n\n"
            f"Current welcome message:\n{settings['welcome_text']}"
        )
        return

    value = args[0].lower()
    if value in ("on", "yes", "true", "1"):
        enabled = True
    elif value in ("off", "no", "false", "0"):
        enabled = False
    else:
        await message.reply_text("Usage: /welcome [on|off]")
        return

    await db.execute(
        """INSERT INTO greetings (chat_id, welcome_enabled) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET welcome_enabled = $2""",
        chat.id, enabled,
    )

    status = "enabled" if enabled else "disabled"
    await message.reply_text(f"Welcome messages {status}.")


@admin_required
async def set_welcome(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the welcome message. Usage: /setwelcome <text>"""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text(
            "Usage: /setwelcome <text>\n\n"
            "Placeholders: {first}, {last}, {fullname}, {username}, "
            "{mention}, {count}, {chatname}, {id}\n\n"
            "Buttons: [Button](buttonurl://example.com)"
        )
        return

    welcome_text = text[1]
    await db.execute(
        """INSERT INTO greetings (chat_id, welcome_text) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET welcome_text = $2""",
        chat.id, welcome_text,
    )

    await message.reply_text("Welcome message updated!")


@admin_required
async def reset_welcome(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset welcome to default. Usage: /resetwelcome"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute(
        """INSERT INTO greetings (chat_id, welcome_text) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET welcome_text = $2""",
        chat.id, DEFAULT_WELCOME,
    )

    await message.reply_text("Welcome message reset to default.")


@admin_required
async def goodbye_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show or toggle goodbye messages. Usage: /goodbye [on|off]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    settings = await get_greetings(chat.id)

    if not args:
        status = "enabled" if settings["goodbye_enabled"] else "disabled"
        await message.reply_text(
            f"Goodbye messages are {status}.\n\n"
            f"Current goodbye message:\n{settings['goodbye_text']}"
        )
        return

    value = args[0].lower()
    if value in ("on", "yes", "true", "1"):
        enabled = True
    elif value in ("off", "no", "false", "0"):
        enabled = False
    else:
        await message.reply_text("Usage: /goodbye [on|off]")
        return

    await db.execute(
        """INSERT INTO greetings (chat_id, goodbye_enabled) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET goodbye_enabled = $2""",
        chat.id, enabled,
    )

    status = "enabled" if enabled else "disabled"
    await message.reply_text(f"Goodbye messages {status}.")


@admin_required
async def set_goodbye(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set the goodbye message. Usage: /setgoodbye <text>"""
    chat = update.effective_chat
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text("Usage: /setgoodbye <text>")
        return

    goodbye_text = text[1]
    await db.execute(
        """INSERT INTO greetings (chat_id, goodbye_text) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET goodbye_text = $2""",
        chat.id, goodbye_text,
    )

    await message.reply_text("Goodbye message updated!")


@admin_required
async def reset_goodbye(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset goodbye to default. Usage: /resetgoodbye"""
    chat = update.effective_chat
    message = update.effective_message

    await db.execute(
        """INSERT INTO greetings (chat_id, goodbye_text) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET goodbye_text = $2""",
        chat.id, DEFAULT_GOODBYE,
    )

    await message.reply_text("Goodbye message reset to default.")


@admin_required
async def clean_welcome(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toggle clean welcome (delete old welcome). Usage: /cleanwelcome [on|off]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /cleanwelcome [on|off]")
        return

    value = args[0].lower()
    clean = 1 if value in ("on", "yes", "true", "1") else 0

    await db.execute(
        """INSERT INTO greetings (chat_id, clean_welcome) VALUES ($1, $2)
           ON CONFLICT (chat_id) DO UPDATE SET clean_welcome = $2""",
        chat.id, clean,
    )

    status = "enabled" if clean else "disabled"
    await message.reply_text(f"Clean welcome {status}.")


@admin_required
async def welcome_mute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toggle welcome mute. Usage: /welcomemute [on|off|time]"""
    chat = update.effective_chat
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /welcomemute [on|off] [time]\nExample: /welcomemute on 1h")
        return

    value = args[0].lower()
    if value in ("on", "yes", "true", "1"):
        mute = True
        mute_time = args[1] if len(args) > 1 else "0"
    elif value in ("off", "no", "false", "0"):
        mute = False
        mute_time = "0"
    else:
        await message.reply_text("Usage: /welcomemute [on|off] [time]")
        return

    await db.execute(
        """INSERT INTO greetings (chat_id, welcome_mute, welcome_mute_time)
           VALUES ($1, $2, $3)
           ON CONFLICT (chat_id) DO UPDATE
           SET welcome_mute = $2, welcome_mute_time = $3""",
        chat.id, mute, mute_time,
    )

    status = "enabled" if mute else "disabled"
    text = f"Welcome mute {status}."
    if mute and mute_time != "0":
        text += f" Duration: {mute_time}"
    await message.reply_text(text)


def setup(app) -> None:
    """Register greetings module handlers."""
    app.add_handler(ChatMemberHandler(new_member, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(ChatMemberHandler(left_member, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(CommandHandler("welcome", welcome_cmd))
    app.add_handler(CommandHandler("setwelcome", set_welcome))
    app.add_handler(CommandHandler("resetwelcome", reset_welcome))
    app.add_handler(CommandHandler("goodbye", goodbye_cmd))
    app.add_handler(CommandHandler("setgoodbye", set_goodbye))
    app.add_handler(CommandHandler("resetgoodbye", reset_goodbye))
    app.add_handler(CommandHandler("cleanwelcome", clean_welcome))
    app.add_handler(CommandHandler("welcomemute", welcome_mute_cmd))
