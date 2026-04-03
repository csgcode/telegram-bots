# Telegram Bots

Monorepo for Telegram bots that run on your infrastructure.

## Layout

```text
telegram-bots/
  jellyfin-telegram-bot/
    .env.example
    pyproject.toml
    README.md
    src/
    tests/
```

## Conventions

- Each bot lives in its own folder.
- Each bot has its own `pyproject.toml`, `.env`, runtime entrypoint, and service definition.
- Shared code should be introduced only when multiple bots actually need the same logic.
- Deployment can still happen bot-by-bot on the Pi.

## Current Bots

- `jellyfin-telegram-bot`: receives Telegram media from approved users and routes it into configured Jellyfin folders.

## Suggested Growth Path

If more bots are added later, keep this shape:

```text
telegram-bots/
  jellyfin-telegram-bot/
  some-other-bot/
  shared/
```

Only add `shared/` after duplication becomes real.
