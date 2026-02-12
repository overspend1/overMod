"""
Message utility functions for extracting users, parsing time, etc.
"""

import re
import logging
from typing import Optional

from telegram import Message, Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


def mention_html(user_id: int, name: str) -> str:
    """Create an HTML mention link for a user."""
    return f'<a href="tg://user?id={user_id}">{name}</a>'


async def extract_user_and_reason(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> tuple[Optional[int], Optional[str]]:
    """
    Extract user_id and reason from a command message.
    Supports: reply, @username, user_id as arguments.
    Returns (user_id, reason) or (None, None).
    """
    message = update.effective_message
    args = context.args or []

    # If replying to a message
    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        reason = " ".join(args) if args else None
        return user_id, reason

    # If args provided
    if args:
        # First arg could be user_id or @username
        first_arg = args[0]

        if first_arg.isdigit():
            user_id = int(first_arg)
            reason = " ".join(args[1:]) if len(args) > 1 else None
            return user_id, reason

        if first_arg.startswith("@"):
            username = first_arg.lstrip("@")
            try:
                # Try to get user by username via message entities
                for entity in message.entities or []:
                    if entity.type == "text_mention":
                        return entity.user.id, " ".join(args[1:]) or None
                # Fallback: try looking up in our database
                from bot.database import db
                row = await db.fetchrow(
                    "SELECT user_id FROM users WHERE username = $1", username
                )
                if row:
                    user_id = row["user_id"]
                    reason = " ".join(args[1:]) if len(args) > 1 else None
                    return user_id, reason
            except Exception:
                pass

        # Check text_mention entities
        for entity in message.entities or []:
            if entity.type == "text_mention":
                reason = " ".join(args[1:]) if len(args) > 1 else None
                return entity.user.id, reason

    return None, None


async def get_user_from_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> Optional[int]:
    """Get user_id from reply or argument."""
    user_id, _ = await extract_user_and_reason(update, context)
    return user_id


def parse_time(time_str: str) -> Optional[int]:
    """
    Parse a time string like '1h', '30m', '1d' into seconds.
    Returns None if invalid.
    """
    if not time_str:
        return None

    match = re.match(r"^(\d+)([smhdw])$", time_str.lower().strip())
    if not match:
        return None

    amount = int(match.group(1))
    unit = match.group(2)

    multipliers = {
        "s": 1,
        "m": 60,
        "h": 3600,
        "d": 86400,
        "w": 604800,
    }

    return amount * multipliers.get(unit, 0)


def format_time(seconds: int) -> str:
    """Format seconds into a human-readable string."""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        return f"{seconds // 60}m"
    elif seconds < 86400:
        return f"{seconds // 3600}h"
    else:
        return f"{seconds // 86400}d"
