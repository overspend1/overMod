"""
Chat status helpers - check permissions for users and bot.
"""

import logging
from functools import lru_cache

from telegram import Chat, ChatMember, Update
from telegram.constants import ChatMemberStatus, ChatType
from telegram.ext import ContextTypes

from bot.config import config

logger = logging.getLogger(__name__)


async def is_user_admin(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, chat_id: int = None
) -> bool:
    """Check if a user is an admin in the chat."""
    if user_id in config.SUDO_USERS:
        return True
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def is_user_creator(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, chat_id: int = None
) -> bool:
    """Check if a user is the chat creator."""
    if user_id == config.OWNER_ID:
        return True
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, user_id)
        return member.status == ChatMemberStatus.OWNER
    except Exception:
        return False


async def is_bot_admin(
    update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int = None
) -> bool:
    """Check if the bot is an admin."""
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, context.bot.id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def can_restrict(
    update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int = None
) -> bool:
    """Check if the bot can restrict members."""
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, context.bot.id)
        return member.can_restrict_members if member.status == ChatMemberStatus.ADMINISTRATOR else False
    except Exception:
        return False


async def can_pin(
    update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int = None
) -> bool:
    """Check if the bot can pin messages."""
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, context.bot.id)
        return member.can_pin_messages if member.status == ChatMemberStatus.ADMINISTRATOR else False
    except Exception:
        return False


async def can_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int = None
) -> bool:
    """Check if the bot can delete messages."""
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, context.bot.id)
        return member.can_delete_messages if member.status == ChatMemberStatus.ADMINISTRATOR else False
    except Exception:
        return False


async def can_promote(
    update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int = None
) -> bool:
    """Check if the bot can promote members."""
    target_chat_id = chat_id or update.effective_chat.id
    try:
        member = await context.bot.get_chat_member(target_chat_id, context.bot.id)
        return member.can_promote_members if member.status == ChatMemberStatus.ADMINISTRATOR else False
    except Exception:
        return False


def is_private(chat: Chat) -> bool:
    """Check if the chat is a private message."""
    return chat.type == ChatType.PRIVATE
