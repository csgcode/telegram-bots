from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class AppSettings:
    sqlite_db_path: Path


def load_settings() -> AppSettings:
    raw_db_path = os.getenv("TELEGRAM_BOTS_SQLITE_DB_PATH", "").strip()
    if not raw_db_path:
        raise SettingsError("Missing required environment variable: TELEGRAM_BOTS_SQLITE_DB_PATH")

    sqlite_db_path = Path(raw_db_path).expanduser()
    if not sqlite_db_path.is_absolute():
        raise SettingsError("TELEGRAM_BOTS_SQLITE_DB_PATH must be an absolute path.")

    return AppSettings(sqlite_db_path=sqlite_db_path.resolve())
