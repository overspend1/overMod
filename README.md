# overMod

A modular Telegram group management bot built in Python. Inspired by [Miss Rose](https://missrose.org), built from scratch by [@overspend1](https://t.me/overspend1).

Uses **python-telegram-bot v21** (async) with **NeonDB** (PostgreSQL) for persistent storage.

## Features

overMod ships with 19 modules covering every aspect of group management:

| Module | Commands | Description |
|--------|----------|-------------|
| **Admin** | `/ban`, `/tban`, `/unban`, `/kick`, `/mute`, `/tmute`, `/unmute`, `/promote`, `/demote`, `/adminlist`, `/invitelink`, `/title` | Full admin toolkit |
| **Anti-Flood** | `/setflood`, `/flood`, `/setfloodmode` | Flood protection with configurable limits and actions |
| **Blacklists** | `/addblacklist`, `/unblacklist`, `/blacklist`, `/blacklistmode` | Word/phrase blacklisting with ban/kick/mute/warn actions |
| **Connections** | `/connect`, `/disconnect`, `/connection` | Manage groups from PM |
| **Disabled** | `/disable`, `/enable`, `/disabled`, `/enableall` | Per-chat command toggling |
| **Federations** | `/newfed`, `/delfed`, `/fedinfo`, `/joinfed`, `/leavefed`, `/fban`, `/unfban`, `/fpromote`, `/fdemote`, `/fedadmins`, `/chatfed` | Cross-group ban management |
| **Filters** | `/filter`, `/stop`, `/filters` | Keyword auto-replies with media support |
| **Greetings** | `/welcome`, `/setwelcome`, `/resetwelcome`, `/goodbye`, `/setgoodbye`, `/resetgoodbye`, `/cleanwelcome`, `/welcomemute` | Welcome/goodbye with placeholders and buttons |
| **Locks** | `/lock`, `/unlock`, `/locks`, `/locktypes` | Lock message types (audio, video, sticker, URL, etc.) |
| **Log Channel** | `/logchannel`, `/setlog`, `/unsetlog` | Admin action logging |
| **Notes** | `/save`, `/get`, `#notename`, `/notes`, `/clear`, `/clearall` | Saved messages with media and buttons |
| **Pins** | `/pin`, `/unpin`, `/unpinall`, `/pinned`, `/antichannelpin`, `/cleanlinked` | Pin management |
| **Purge** | `/purge`, `/del` | Bulk message deletion |
| **Reports** | `/report`, `/reports`, `@admin` | User reporting to admins |
| **Rules** | `/rules`, `/setrules`, `/clearrules` | Group rules |
| **Stickers** | `/stickerban`, `/unstickerban`, `/stickerbans` | Sticker pack blacklisting |
| **Users** | *(background)* | User/chat tracking for lookups |
| **Warns** | `/warn`, `/warns`, `/resetwarn`, `/resetallwarns`, `/warnlimit`, `/warnmode` | Warning system with configurable limits |
| **Misc** | `/start`, `/help`, `/id`, `/info`, `/ping`, `/markdownhelp`, `/stats` | Utility commands |

## Setup

### Prerequisites

- Python 3.11+
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A [NeonDB](https://neon.tech) database (free tier works)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/overspend1/overMod.git
cd overMod
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and fill in your values:
```bash
cp .env.example .env
```

4. Run the bot:
```bash
python -m bot
```

### Docker

```bash
docker compose up -d
```

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `DATABASE_URL` | Yes | NeonDB PostgreSQL connection string |
| `OWNER_ID` | Yes | Your Telegram user ID |
| `OWNER_USERNAME` | No | Your Telegram username (default: `overspend1`) |
| `BOT_USERNAME` | No | Bot's username (for deep-link URLs) |
| `BOT_NAME` | No | Bot display name (default: `overMod`) |
| `SUDO_USERS` | No | Comma-separated list of sudo user IDs |
| `LOG_GROUP_ID` | No | Group/channel ID for startup logs |
| `SUPPORT_CHAT` | No | Support chat username (without @) |
| `WEBHOOK_URL` | No | Webhook URL (leave empty for polling) |
| `PORT` | No | Webhook port (default: `8443`) |

## Architecture

```
bot/
  __init__.py          # Package metadata
  __main__.py          # Entry point, module loader
  config.py            # Environment config
  database/
    __init__.py
    db.py              # NeonDB async connection pool + schema
  helpers/
    __init__.py
    chat_status.py     # Permission checks
    decorators.py      # @admin_required, @sudo_required, etc.
    message_utils.py   # User extraction, time parsing
    string_utils.py    # Welcome formatting, button parsing
  modules/
    __init__.py        # Module registry
    admin.py           # Ban, kick, mute, promote
    antiflood.py       # Flood protection
    blacklists.py      # Word blacklisting
    connections.py     # PM-to-group connections
    disabled.py        # Command toggling
    federations.py     # Cross-group federations
    filters.py         # Keyword auto-replies
    greetings.py       # Welcome/goodbye
    locks.py           # Message type locks
    log_channel.py     # Action logging
    misc.py            # Utility commands
    notes.py           # Saved notes
    pins.py            # Pin management
    purge.py           # Message purging
    reports.py         # User reporting
    rules.py           # Group rules
    stickers.py        # Sticker blacklisting
    users.py           # User/chat tracking
    warns.py           # Warning system
```

Each module is self-contained with a `setup(app)` function that registers its handlers. The module loader in `__main__.py` dynamically imports and initializes them all at startup.

## NeonDB Integration

The bot uses [NeonDB](https://neon.tech) (serverless PostgreSQL) via `asyncpg` for high-performance async database operations. Tables are auto-created on first run. The connection pool is configured with SSL required (NeonDB mandate) and supports 2-20 concurrent connections.

## Deployment

### Railway / Render / Fly.io

1. Connect your GitHub repo
2. Set the environment variables
3. Set the start command to `python -m bot`

### Heroku

Uses the included `Procfile` - deploy as a worker dyno.

## License

MIT
