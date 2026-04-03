from __future__ import annotations

import logging

from jellyfin_telegram_bot.bot import JellyfinTelegramBot
from jellyfin_telegram_bot.config import load_config


def main() -> None:
    config = load_config()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    app = JellyfinTelegramBot(config).build_application()
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
