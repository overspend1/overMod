"""
NeonDB (PostgreSQL) async database connection manager.
Uses asyncpg for high-performance async operations.
"""

import logging
from typing import Any, Optional

import asyncpg

from bot.config import config

logger = logging.getLogger(__name__)


class Database:
    """Async PostgreSQL database wrapper for NeonDB."""

    def __init__(self) -> None:
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> None:
        """Establish connection pool to NeonDB."""
        try:
            self.pool = await asyncpg.create_pool(
                dsn=config.DATABASE_URL,
                min_size=2,
                max_size=20,
                command_timeout=60,
                ssl="require",
            )
            logger.info("Connected to NeonDB successfully")
        except Exception as e:
            logger.error("Failed to connect to NeonDB: %s", e)
            raise

    async def disconnect(self) -> None:
        """Close the connection pool."""
        if self.pool:
            await self.pool.close()
            logger.info("Disconnected from NeonDB")

    async def execute(self, query: str, *args: Any) -> str:
        """Execute a query that doesn't return rows."""
        async with self.pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def fetch(self, query: str, *args: Any) -> list[asyncpg.Record]:
        """Fetch multiple rows."""
        async with self.pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def fetchrow(self, query: str, *args: Any) -> Optional[asyncpg.Record]:
        """Fetch a single row."""
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def fetchval(self, query: str, *args: Any) -> Any:
        """Fetch a single value."""
        async with self.pool.acquire() as conn:
            return await conn.fetchval(query, *args)

    async def setup_tables(self) -> None:
        """Create all required tables if they don't exist."""
        async with self.pool.acquire() as conn:
            await conn.execute(SCHEMA_SQL)
        logger.info("Database tables initialized")


# Singleton instance
db = Database()


SCHEMA_SQL = """
-- Users tracking
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username VARCHAR(255),
    first_name VARCHAR(255),
    last_name VARCHAR(255)
);

-- Chats tracking
CREATE TABLE IF NOT EXISTS chats (
    chat_id BIGINT PRIMARY KEY,
    chat_name VARCHAR(255),
    chat_type VARCHAR(50)
);

-- Chat members
CREATE TABLE IF NOT EXISTS chat_members (
    chat_id BIGINT REFERENCES chats(chat_id) ON DELETE CASCADE,
    user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
    PRIMARY KEY (chat_id, user_id)
);

-- Rules
CREATE TABLE IF NOT EXISTS rules (
    chat_id BIGINT PRIMARY KEY,
    rules TEXT NOT NULL DEFAULT ''
);

-- Notes
CREATE TABLE IF NOT EXISTS notes (
    chat_id BIGINT NOT NULL,
    name VARCHAR(255) NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    msgtype INTEGER NOT NULL DEFAULT 0,
    file_id VARCHAR(255) DEFAULT NULL,
    is_reply BOOLEAN NOT NULL DEFAULT FALSE,
    has_buttons BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (chat_id, name)
);

-- Note buttons
CREATE TABLE IF NOT EXISTS note_buttons (
    id SERIAL PRIMARY KEY,
    chat_id BIGINT NOT NULL,
    note_name VARCHAR(255) NOT NULL,
    button_name VARCHAR(255) NOT NULL,
    button_url TEXT NOT NULL,
    same_line BOOLEAN NOT NULL DEFAULT FALSE
);

-- Warnings
CREATE TABLE IF NOT EXISTS warns (
    id SERIAL PRIMARY KEY,
    chat_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    reason TEXT DEFAULT NULL
);

-- Warning settings
CREATE TABLE IF NOT EXISTS warn_settings (
    chat_id BIGINT PRIMARY KEY,
    warn_limit INTEGER NOT NULL DEFAULT 3,
    soft_warn BOOLEAN NOT NULL DEFAULT FALSE
);

-- Filters (keyword auto-replies)
CREATE TABLE IF NOT EXISTS filters (
    chat_id BIGINT NOT NULL,
    keyword VARCHAR(255) NOT NULL,
    reply TEXT NOT NULL DEFAULT '',
    msgtype INTEGER NOT NULL DEFAULT 0,
    file_id VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (chat_id, keyword)
);

-- Blacklisted words
CREATE TABLE IF NOT EXISTS blacklist (
    chat_id BIGINT NOT NULL,
    trigger VARCHAR(255) NOT NULL,
    PRIMARY KEY (chat_id, trigger)
);

-- Blacklist settings
CREATE TABLE IF NOT EXISTS blacklist_settings (
    chat_id BIGINT PRIMARY KEY,
    blacklist_action VARCHAR(50) NOT NULL DEFAULT 'nothing'
);

-- Greetings (welcome / goodbye)
CREATE TABLE IF NOT EXISTS greetings (
    chat_id BIGINT PRIMARY KEY,
    welcome_text TEXT NOT NULL DEFAULT 'Hey {first}, welcome to {chatname}!',
    goodbye_text TEXT NOT NULL DEFAULT 'Nice knowing you, {first}!',
    welcome_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    goodbye_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    clean_welcome BIGINT NOT NULL DEFAULT 0,
    welcome_mute BOOLEAN NOT NULL DEFAULT FALSE,
    welcome_mute_time VARCHAR(50) NOT NULL DEFAULT '0'
);

-- Antiflood
CREATE TABLE IF NOT EXISTS antiflood (
    chat_id BIGINT PRIMARY KEY,
    flood_limit INTEGER NOT NULL DEFAULT 0,
    flood_action VARCHAR(50) NOT NULL DEFAULT 'ban'
);

-- Locks
CREATE TABLE IF NOT EXISTS locks (
    chat_id BIGINT PRIMARY KEY,
    lock_audio BOOLEAN NOT NULL DEFAULT FALSE,
    lock_video BOOLEAN NOT NULL DEFAULT FALSE,
    lock_photo BOOLEAN NOT NULL DEFAULT FALSE,
    lock_document BOOLEAN NOT NULL DEFAULT FALSE,
    lock_sticker BOOLEAN NOT NULL DEFAULT FALSE,
    lock_gif BOOLEAN NOT NULL DEFAULT FALSE,
    lock_url BOOLEAN NOT NULL DEFAULT FALSE,
    lock_bot BOOLEAN NOT NULL DEFAULT FALSE,
    lock_forward BOOLEAN NOT NULL DEFAULT FALSE,
    lock_game BOOLEAN NOT NULL DEFAULT FALSE,
    lock_location BOOLEAN NOT NULL DEFAULT FALSE,
    lock_voice BOOLEAN NOT NULL DEFAULT FALSE,
    lock_contact BOOLEAN NOT NULL DEFAULT FALSE,
    lock_inline BOOLEAN NOT NULL DEFAULT FALSE
);

-- Disabled commands
CREATE TABLE IF NOT EXISTS disabled (
    chat_id BIGINT NOT NULL,
    command VARCHAR(255) NOT NULL,
    PRIMARY KEY (chat_id, command)
);

-- Log channels
CREATE TABLE IF NOT EXISTS log_channels (
    chat_id BIGINT PRIMARY KEY,
    log_channel BIGINT NOT NULL
);

-- Connections (PM connect to group)
CREATE TABLE IF NOT EXISTS connections (
    user_id BIGINT PRIMARY KEY,
    chat_id BIGINT NOT NULL
);

-- Report settings
CREATE TABLE IF NOT EXISTS report_settings (
    chat_id BIGINT PRIMARY KEY,
    reports_enabled BOOLEAN NOT NULL DEFAULT TRUE
);

-- Federations
CREATE TABLE IF NOT EXISTS federations (
    fed_id VARCHAR(36) PRIMARY KEY,
    fed_name VARCHAR(255) NOT NULL,
    owner_id BIGINT NOT NULL
);

-- Federation admins
CREATE TABLE IF NOT EXISTS fed_admins (
    fed_id VARCHAR(36) REFERENCES federations(fed_id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    PRIMARY KEY (fed_id, user_id)
);

-- Federation bans
CREATE TABLE IF NOT EXISTS fed_bans (
    fed_id VARCHAR(36) REFERENCES federations(fed_id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    reason TEXT DEFAULT NULL,
    PRIMARY KEY (fed_id, user_id)
);

-- Federation chats
CREATE TABLE IF NOT EXISTS fed_chats (
    chat_id BIGINT PRIMARY KEY,
    fed_id VARCHAR(36) REFERENCES federations(fed_id) ON DELETE CASCADE
);

-- Sticker blacklist
CREATE TABLE IF NOT EXISTS sticker_blacklist (
    chat_id BIGINT NOT NULL,
    trigger VARCHAR(255) NOT NULL,
    PRIMARY KEY (chat_id, trigger)
);

-- Pin settings
CREATE TABLE IF NOT EXISTS pin_settings (
    chat_id BIGINT PRIMARY KEY,
    clean_linked BOOLEAN NOT NULL DEFAULT FALSE,
    anti_channel_pin BOOLEAN NOT NULL DEFAULT FALSE
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_warns_chat_user ON warns(chat_id, user_id);
CREATE INDEX IF NOT EXISTS idx_notes_chat ON notes(chat_id);
CREATE INDEX IF NOT EXISTS idx_filters_chat ON filters(chat_id);
CREATE INDEX IF NOT EXISTS idx_blacklist_chat ON blacklist(chat_id);
CREATE INDEX IF NOT EXISTS idx_chat_members_chat ON chat_members(chat_id);
CREATE INDEX IF NOT EXISTS idx_chat_members_user ON chat_members(user_id);
CREATE INDEX IF NOT EXISTS idx_fed_bans_user ON fed_bans(user_id);
CREATE INDEX IF NOT EXISTS idx_note_buttons_chat ON note_buttons(chat_id, note_name);
"""
