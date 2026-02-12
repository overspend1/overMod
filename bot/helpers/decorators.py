"""
Decorators for command handlers.
"""

import logging
from functools import wraps
from typing import Callable, Any

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from bot.config import config
from bot.helpers.chat_status import is_user_admin
from bot.database import db

logger = logging.getLogger(__name__)


def admin_required(func: Callable) -> Callable:
    """Decorator to restrict command to chat admins only."""

    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args: Any, **kwargs: Any) -> Any:
        user = update.effective_user
        chat = update.effective_chat

        if chat.type == ChatType.PRIVATE:
            return await func(update, context, *args, **kwargs)

        if not await is_user_admin(update, context, user.id):
            await update.effective_message.reply_text(
                "You need to be an admin to use this command."
            )
            return None
        return await func(update, context, *args, **kwargs)

    return wrapper


def sudo_required(func: Callable) -> Callable:
    """Decorator to restrict command to sudo users only."""

    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args: Any, **kwargs: Any) -> Any:
        user = update.effective_user
        if user.id not in config.SUDO_USERS:
            await update.effective_message.reply_text(
                "This command is restricted to bot sudoers."
            )
            return None
        return await func(update, context, *args, **kwargs)

    return wrapper


def connection_aware(func: Callable) -> Callable:
    """Decorator that resolves the connected chat for PM commands."""

    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args: Any, **kwargs: Any) -> Any:
        chat = update.effective_chat
        user = update.effective_user

        if chat.type == ChatType.PRIVATE:
            # Check if user is connected to a chat
            row = await db.fetchrow(
                "SELECT chat_id FROM connections WHERE user_id = $1", user.id
            )
            if row:
                context.chat_data["connected_chat"] = row["chat_id"]
            else:
                await update.effective_message.reply_text(
                    "You need to connect to a chat first!\nUse /connect <chat_id>"
                )
                return None
        else:
            context.chat_data["connected_chat"] = chat.id

        return await func(update, context, *args, **kwargs)

    return wrapper


def group_only(func: Callable) -> Callable:
    """Decorator to restrict command to group chats only."""

    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args: Any, **kwargs: Any) -> Any:
        chat = update.effective_chat
        if chat.type == ChatType.PRIVATE:
            await update.effective_message.reply_text(
                "This command can only be used in groups."
            )
            return None
        return await func(update, context, *args, **kwargs)

    return wrapper
