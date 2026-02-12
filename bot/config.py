"""
Configuration loader for overMod bot.
Reads from environment variables or .env file.
"""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    """Bot configuration loaded from environment variables."""

    # Required
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    OWNER_ID: int = int(os.getenv("OWNER_ID", "0"))
    OWNER_USERNAME: str = os.getenv("OWNER_USERNAME", "overspend1")

    # Optional
    SUDO_USERS: list[int] = field(default_factory=list)
    LOG_GROUP_ID: int = int(os.getenv("LOG_GROUP_ID", "0"))
    WORKERS: int = int(os.getenv("WORKERS", "8"))
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")
    PORT: int = int(os.getenv("PORT", "8443"))
    BOT_USERNAME: str = os.getenv("BOT_USERNAME", "")
    BOT_NAME: str = os.getenv("BOT_NAME", "overMod")
    SUPPORT_CHAT: str = os.getenv("SUPPORT_CHAT", "")

    def __post_init__(self) -> None:
        sudo_str = os.getenv("SUDO_USERS", "")
        if sudo_str:
            self.SUDO_USERS = [int(x.strip()) for x in sudo_str.split(",") if x.strip()]
        if self.OWNER_ID and self.OWNER_ID not in self.SUDO_USERS:
            self.SUDO_USERS.append(self.OWNER_ID)

    def validate(self) -> None:
        """Validate that required config values are set."""
        if not self.BOT_TOKEN:
            raise ValueError("BOT_TOKEN environment variable is required")
        if not self.DATABASE_URL:
            raise ValueError("DATABASE_URL environment variable is required (NeonDB connection string)")
        if not self.OWNER_ID:
            raise ValueError("OWNER_ID environment variable is required")


config = Config()
