"""
String formatting utilities - welcome messages, button parsing, etc.
"""

import re
from typing import Optional
from telegram import InlineKeyboardButton


def format_welcome(
    text: str,
    first: str = "",
    last: str = "",
    fullname: str = "",
    username: str = "",
    mention: str = "",
    count: int = 0,
    chatname: str = "",
    user_id: int = 0,
) -> str:
    """
    Format a welcome/goodbye message with placeholders.
    Supported placeholders: {first}, {last}, {fullname}, {username},
    {mention}, {count}, {chatname}, {id}
    """
    replacements = {
        "{first}": first,
        "{last}": last,
        "{fullname}": fullname,
        "{username}": f"@{username}" if username else mention,
        "{mention}": mention,
        "{count}": str(count),
        "{chatname}": chatname,
        "{id}": str(user_id),
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    return text


def split_quotes(text: str) -> list[str]:
    """
    Split text by spaces, but keep quoted strings together.
    Example: 'hello "world foo" bar' -> ['hello', 'world foo', 'bar']
    """
    if not text:
        return []

    result = []
    current = ""
    in_quotes = False

    for char in text:
        if char == '"':
            in_quotes = not in_quotes
        elif char == " " and not in_quotes:
            if current:
                result.append(current)
                current = ""
        else:
            current += char

    if current:
        result.append(current)

    return result


def button_markdown_parser(text: str) -> tuple[str, list[dict]]:
    """
    Parse button markdown from text.
    Format: [Button Text](buttonurl://example.com)
    Same line: [Button Text](buttonurl://example.com:same)

    Returns (cleaned_text, buttons_list)
    """
    buttons = []
    pattern = r"\[(.+?)\]\(buttonurl://(.+?)\)"

    def replace_button(match: re.Match) -> str:
        button_name = match.group(1)
        button_url = match.group(2)
        same_line = False

        if button_url.endswith(":same"):
            button_url = button_url[:-5]
            same_line = True

        buttons.append({
            "name": button_name,
            "url": button_url,
            "same_line": same_line,
        })
        return ""

    cleaned_text = re.sub(pattern, replace_button, text).strip()
    return cleaned_text, buttons


def build_keyboard(buttons: list[dict]) -> list[list[InlineKeyboardButton]]:
    """
    Build an InlineKeyboardMarkup-compatible button layout from parsed buttons.
    """
    keyboard: list[list[InlineKeyboardButton]] = []

    for btn in buttons:
        ik_button = InlineKeyboardButton(text=btn["name"], url=btn["url"])
        if btn.get("same_line") and keyboard:
            keyboard[-1].append(ik_button)
        else:
            keyboard.append([ik_button])

    return keyboard
