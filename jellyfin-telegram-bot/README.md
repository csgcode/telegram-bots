# Jellyfin Telegram Bot

This bot accepts Telegram media messages from approved users and moves them into predefined Jellyfin folders on your Raspberry Pi.

## Workflow

1. Send or forward a video file to the bot.
2. Reply to that media message with a route command such as `/movies`.
3. The bot downloads the file to a temporary path and atomically moves it into the configured destination folder.
4. Jellyfin detects the new file from its normal library monitoring.

The bot also remembers your latest media message per chat, so `/movies` can work without a reply if your last message in that chat was the media upload.

## Security Model

- Only Telegram numeric user IDs listed in `ALLOWED_USER_IDS` can use the bot.
- Route commands are fixed from config. Chat messages never supply filesystem paths.
- Files are written only into configured destination directories.
- Downloads are staged through a temporary file before being renamed into place.

## Commands

- `/start` shows basic usage.
- `/help` shows help text.
- `/routes` lists available route commands.
- `/<route>` saves the replied-to media, or your latest uploaded media in the same chat.
- `/save` saves to `DEFAULT_ROUTE` when configured.

Example:

```text
Forward a movie file
Reply: /movies
```

## Configuration

The repo uses a shared root `.env`. From the repository root, copy `.env.example` to `.env` and update the Jellyfin bot settings.

```env
JELLYFIN_TELEGRAM_BOT_TOKEN=123456:telegram-bot-token
JELLYFIN_TELEGRAM_ALLOWED_USER_IDS=111111111,222222222
JELLYFIN_TELEGRAM_ROUTES=movies=/home/csg/media/Movies;shows=/home/csg/media/Shows;downloads=/home/csg/Downloads
JELLYFIN_TELEGRAM_DEFAULT_ROUTE=
JELLYFIN_TELEGRAM_TEMP_DIR=/home/csg/.cache/jellyfin-telegram-bot
JELLYFIN_TELEGRAM_LOG_LEVEL=INFO
```

### Route Format

`ROUTES` is a semicolon-separated list of `name=/absolute/path` pairs.

Rules:

- Route names become command names like `/movies`
- Route names may contain only letters, numbers, and underscores
- Destination paths must be absolute
- If `DEFAULT_ROUTE` is set to one of those route names, `/save` uses it

## Local Run

Install dependencies and start the bot:

```bash
cd /path/to/telegram-bots
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
jellyfin-telegram-bot
```

## Pi Deployment

Suggested location:

```bash
/home/csg/apps/telegram-bots
```

Suggested `systemd --user` unit:

```ini
[Unit]
Description=Jellyfin Telegram Bot
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/csg/apps/telegram-bots
EnvironmentFile=/home/csg/apps/telegram-bots/.env
ExecStart=/home/csg/apps/telegram-bots/.venv/bin/jellyfin-telegram-bot
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

Then:

```bash
systemctl --user daemon-reload
systemctl --user enable --now jellyfin-telegram-bot.service
journalctl --user -u jellyfin-telegram-bot.service -f
```
