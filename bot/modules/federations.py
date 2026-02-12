"""
Federations module - cross-group ban management.
Mirrors Rose's /newfed, /delfed, /fedinfo, /joinfed, /leavefed,
/fpromote, /fdemote, /fban, /unfban, /fedadmins, /fedbans, /chatfed commands.
"""

import logging
import uuid

from telegram import Update
from telegram.constants import ParseMode, ChatType
from telegram.ext import ContextTypes, CommandHandler

from bot.helpers.decorators import admin_required
from bot.helpers.chat_status import is_user_admin, is_user_creator
from bot.helpers.message_utils import mention_html, extract_user_and_reason
from bot.database import db
from bot.config import config

logger = logging.getLogger(__name__)


async def new_fed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Create a new federation. Usage: /newfed <name>"""
    user = update.effective_user
    message = update.effective_message

    text = message.text.split(None, 1)
    if len(text) < 2:
        await message.reply_text("Usage: /newfed <federation name>")
        return

    fed_name = text[1].strip()
    if len(fed_name) > 64:
        await message.reply_text("Federation name too long (max 64 characters).")
        return

    # Check if user already owns a fed
    existing = await db.fetchrow(
        "SELECT fed_id FROM federations WHERE owner_id = $1", user.id
    )
    if existing and user.id not in config.SUDO_USERS:
        await message.reply_text("You already own a federation. Delete it first with /delfed.")
        return

    fed_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO federations (fed_id, fed_name, owner_id) VALUES ($1, $2, $3)",
        fed_id, fed_name, user.id,
    )
    # Owner is also an admin
    await db.execute(
        "INSERT INTO fed_admins (fed_id, user_id) VALUES ($1, $2)",
        fed_id, user.id,
    )

    await message.reply_text(
        f"Federation <b>{fed_name}</b> created!\n"
        f"Federation ID: <code>{fed_id}</code>\n\n"
        "Use /joinfed to add groups to this federation.",
        parse_mode=ParseMode.HTML,
    )


async def del_fed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete your federation. Usage: /delfed <fed_id>"""
    user = update.effective_user
    message = update.effective_message
    args = context.args

    if not args:
        await message.reply_text("Usage: /delfed <fed_id>")
        return

    fed_id = args[0]
    row = await db.fetchrow(
        "SELECT owner_id, fed_name FROM federations WHERE fed_id = $1", fed_id
    )
    if not row:
        await message.reply_text("Federation not found.")
        return

    if row["owner_id"] != user.id and user.id not in config.SUDO_USERS:
        await message.reply_text("Only the federation owner can delete it.")
        return

    await db.execute("DELETE FROM federations WHERE fed_id = $1", fed_id)
    await message.reply_text(f"Federation <b>{row['fed_name']}</b> deleted.", parse_mode=ParseMode.HTML)


async def fed_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Get federation info. Usage: /fedinfo <fed_id>"""
    message = update.effective_message
    args = context.args

    if not args:
        # Try to get fed from current chat
        chat = update.effective_chat
        row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
        if not row:
            await message.reply_text("Usage: /fedinfo <fed_id>")
            return
        fed_id = row["fed_id"]
    else:
        fed_id = args[0]

    fed = await db.fetchrow(
        "SELECT fed_id, fed_name, owner_id FROM federations WHERE fed_id = $1", fed_id
    )
    if not fed:
        await message.reply_text("Federation not found.")
        return

    admin_count = await db.fetchval(
        "SELECT COUNT(*) FROM fed_admins WHERE fed_id = $1", fed_id
    )
    ban_count = await db.fetchval(
        "SELECT COUNT(*) FROM fed_bans WHERE fed_id = $1", fed_id
    )
    chat_count = await db.fetchval(
        "SELECT COUNT(*) FROM fed_chats WHERE fed_id = $1", fed_id
    )

    owner_mention = mention_html(fed["owner_id"], str(fed["owner_id"]))
    await message.reply_text(
        f"<b>Federation Info:</b>\n"
        f"Name: {fed['fed_name']}\n"
        f"ID: <code>{fed['fed_id']}</code>\n"
        f"Owner: {owner_mention}\n"
        f"Admins: {admin_count}\n"
        f"Banned users: {ban_count}\n"
        f"Connected chats: {chat_count}",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def join_fed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Join a federation. Usage: /joinfed <fed_id>"""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message
    args = context.args

    if chat.type == ChatType.PRIVATE:
        await message.reply_text("This command is for groups only.")
        return

    if not args:
        await message.reply_text("Usage: /joinfed <fed_id>")
        return

    if not await is_user_creator(update, context, user.id):
        await message.reply_text("Only the group creator can join a federation.")
        return

    fed_id = args[0]
    fed = await db.fetchrow("SELECT fed_name FROM federations WHERE fed_id = $1", fed_id)
    if not fed:
        await message.reply_text("Federation not found.")
        return

    existing = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
    if existing:
        await message.reply_text("This chat is already in a federation. Leave first with /leavefed.")
        return

    await db.execute(
        "INSERT INTO fed_chats (chat_id, fed_id) VALUES ($1, $2)", chat.id, fed_id
    )

    await message.reply_text(
        f"Joined federation <b>{fed['fed_name']}</b>!",
        parse_mode=ParseMode.HTML,
    )


@admin_required
async def leave_fed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Leave the current federation. Usage: /leavefed"""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message

    if not await is_user_creator(update, context, user.id):
        await message.reply_text("Only the group creator can leave a federation.")
        return

    result = await db.execute("DELETE FROM fed_chats WHERE chat_id = $1", chat.id)
    if result == "DELETE 0":
        await message.reply_text("This chat is not in any federation.")
    else:
        await message.reply_text("Left the federation.")


async def fed_promote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Promote a user to federation admin. Usage: /fpromote <user>"""
    user = update.effective_user
    message = update.effective_message

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("Usage: /fpromote <user>")
        return

    # Find the user's owned federation
    fed = await db.fetchrow("SELECT fed_id, fed_name FROM federations WHERE owner_id = $1", user.id)
    if not fed:
        await message.reply_text("You don't own a federation.")
        return

    await db.execute(
        """INSERT INTO fed_admins (fed_id, user_id) VALUES ($1, $2)
           ON CONFLICT (fed_id, user_id) DO NOTHING""",
        fed["fed_id"], user_id,
    )

    user_mention = mention_html(user_id, str(user_id))
    await message.reply_text(
        f"Promoted {user_mention} as a federation admin of <b>{fed['fed_name']}</b>.",
        parse_mode=ParseMode.HTML,
    )


async def fed_demote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Demote a federation admin. Usage: /fdemote <user>"""
    user = update.effective_user
    message = update.effective_message

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("Usage: /fdemote <user>")
        return

    fed = await db.fetchrow("SELECT fed_id, fed_name FROM federations WHERE owner_id = $1", user.id)
    if not fed:
        await message.reply_text("You don't own a federation.")
        return

    if user_id == user.id:
        await message.reply_text("You can't demote yourself from your own federation.")
        return

    await db.execute(
        "DELETE FROM fed_admins WHERE fed_id = $1 AND user_id = $2",
        fed["fed_id"], user_id,
    )

    user_mention = mention_html(user_id, str(user_id))
    await message.reply_text(
        f"Demoted {user_mention} from federation <b>{fed['fed_name']}</b>.",
        parse_mode=ParseMode.HTML,
    )


async def fed_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ban a user from the federation. Usage: /fban <user> [reason]"""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat

    user_id, reason = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("Usage: /fban <user> [reason]")
        return

    # Find fed from chat or user's owned fed
    fed_id = None
    if chat.type != ChatType.PRIVATE:
        row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
        if row:
            fed_id = row["fed_id"]

    if not fed_id:
        row = await db.fetchrow("SELECT fed_id FROM federations WHERE owner_id = $1", user.id)
        if row:
            fed_id = row["fed_id"]

    if not fed_id:
        await message.reply_text("This chat is not part of a federation, and you don't own one.")
        return

    # Check if user is fed admin
    is_fed_admin = await db.fetchrow(
        "SELECT user_id FROM fed_admins WHERE fed_id = $1 AND user_id = $2",
        fed_id, user.id,
    )
    if not is_fed_admin and user.id not in config.SUDO_USERS:
        await message.reply_text("You're not a federation admin.")
        return

    await db.execute(
        """INSERT INTO fed_bans (fed_id, user_id, reason) VALUES ($1, $2, $3)
           ON CONFLICT (fed_id, user_id) DO UPDATE SET reason = $3""",
        fed_id, user_id, reason,
    )

    fed = await db.fetchrow("SELECT fed_name FROM federations WHERE fed_id = $1", fed_id)
    user_mention = mention_html(user_id, str(user_id))
    text = f"Federation banned {user_mention} from <b>{fed['fed_name']}</b>!"
    if reason:
        text += f"\nReason: {reason}"

    await message.reply_text(text, parse_mode=ParseMode.HTML)

    # Ban from all connected chats
    chats = await db.fetch("SELECT chat_id FROM fed_chats WHERE fed_id = $1", fed_id)
    for chat_row in chats:
        try:
            await context.bot.ban_chat_member(chat_row["chat_id"], user_id)
        except Exception:
            pass


async def unfed_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unban a user from the federation. Usage: /unfban <user>"""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat

    user_id, _ = await extract_user_and_reason(update, context)
    if not user_id:
        await message.reply_text("Usage: /unfban <user>")
        return

    fed_id = None
    if chat.type != ChatType.PRIVATE:
        row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
        if row:
            fed_id = row["fed_id"]

    if not fed_id:
        row = await db.fetchrow("SELECT fed_id FROM federations WHERE owner_id = $1", user.id)
        if row:
            fed_id = row["fed_id"]

    if not fed_id:
        await message.reply_text("This chat is not part of a federation, and you don't own one.")
        return

    is_fed_admin = await db.fetchrow(
        "SELECT user_id FROM fed_admins WHERE fed_id = $1 AND user_id = $2",
        fed_id, user.id,
    )
    if not is_fed_admin and user.id not in config.SUDO_USERS:
        await message.reply_text("You're not a federation admin.")
        return

    await db.execute(
        "DELETE FROM fed_bans WHERE fed_id = $1 AND user_id = $2", fed_id, user_id
    )

    user_mention = mention_html(user_id, str(user_id))
    await message.reply_text(
        f"Unbanned {user_mention} from the federation.",
        parse_mode=ParseMode.HTML,
    )

    # Unban from all connected chats
    chats = await db.fetch("SELECT chat_id FROM fed_chats WHERE fed_id = $1", fed_id)
    for chat_row in chats:
        try:
            await context.bot.unban_chat_member(chat_row["chat_id"], user_id)
        except Exception:
            pass


async def fed_admins_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List federation admins. Usage: /fedadmins <fed_id>"""
    message = update.effective_message
    args = context.args
    chat = update.effective_chat

    if not args:
        row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
        if not row:
            await message.reply_text("Usage: /fedadmins <fed_id>")
            return
        fed_id = row["fed_id"]
    else:
        fed_id = args[0]

    fed = await db.fetchrow("SELECT fed_name FROM federations WHERE fed_id = $1", fed_id)
    if not fed:
        await message.reply_text("Federation not found.")
        return

    admins = await db.fetch("SELECT user_id FROM fed_admins WHERE fed_id = $1", fed_id)
    admin_list = [mention_html(a["user_id"], str(a["user_id"])) for a in admins]

    text = f"<b>Admins of {fed['fed_name']}:</b>\n" + "\n".join(f"  - {a}" for a in admin_list)
    await message.reply_text(text, parse_mode=ParseMode.HTML)


async def chat_fed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show which federation this chat is in. Usage: /chatfed"""
    chat = update.effective_chat
    message = update.effective_message

    row = await db.fetchrow("SELECT fed_id FROM fed_chats WHERE chat_id = $1", chat.id)
    if not row:
        await message.reply_text("This chat is not part of any federation.")
        return

    fed = await db.fetchrow(
        "SELECT fed_name, fed_id FROM federations WHERE fed_id = $1", row["fed_id"]
    )
    if fed:
        await message.reply_text(
            f"This chat is part of: <b>{fed['fed_name']}</b>\n"
            f"ID: <code>{fed['fed_id']}</code>",
            parse_mode=ParseMode.HTML,
        )


def setup(app) -> None:
    """Register federations module handlers."""
    app.add_handler(CommandHandler("newfed", new_fed))
    app.add_handler(CommandHandler("delfed", del_fed))
    app.add_handler(CommandHandler("fedinfo", fed_info))
    app.add_handler(CommandHandler("joinfed", join_fed))
    app.add_handler(CommandHandler("leavefed", leave_fed))
    app.add_handler(CommandHandler("fpromote", fed_promote))
    app.add_handler(CommandHandler("fdemote", fed_demote))
    app.add_handler(CommandHandler("fban", fed_ban))
    app.add_handler(CommandHandler("unfban", unfed_ban))
    app.add_handler(CommandHandler("fedadmins", fed_admins_list))
    app.add_handler(CommandHandler("chatfed", chat_fed))
