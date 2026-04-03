# Telegram Bots

Monorepo for Telegram bots that run on your infrastructure.

## Layout

```text
telegram-bots/
  .env.example
  pyproject.toml
  jellyfin-telegram-bot/
    README.md
    src/
    tests/
```

## Conventions

- Each bot lives in its own folder.
- Shared Python dependencies are managed from the repo root.
- Shared environment lives in the repo root `.env`.
- Each bot should use namespaced environment variables so multiple bots can coexist safely.
- Shared code should be introduced only when multiple bots actually need the same logic.
- Deployment can still happen bot-by-bot on the Pi, but installs should be run from the repo root.

## Current Bots

- `jellyfin-telegram-bot`: receives Telegram media from approved users and routes it into configured Jellyfin folders.

## Setup

Create the shared environment file:

```bash
cp .env.example .env
```

Install the repo once at the root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Suggested Growth Path

If more bots are added later, keep this shape:

```text
telegram-bots/
  pyproject.toml
  .env
  jellyfin-telegram-bot/
  some-other-bot/
  shared/
```

Only add `shared/` after duplication becomes real.
