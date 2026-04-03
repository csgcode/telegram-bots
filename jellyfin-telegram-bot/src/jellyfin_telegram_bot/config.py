from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import find_dotenv, load_dotenv
except ModuleNotFoundError:  # pragma: no cover
    def find_dotenv(*_: object, **__: object) -> str:
        return ""

    def load_dotenv(*_: object, **__: object) -> bool:
        return False

ROUTE_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


@dataclass(frozen=True)
class AppConfig:
    bot_token: str
    allowed_user_ids: frozenset[int]
    routes: dict[str, Path]
    default_route: str | None
    temp_dir: Path
    log_level: str


def load_config() -> AppConfig:
    env_file = os.getenv("TELEGRAM_BOTS_ENV_FILE") or find_dotenv(usecwd=True)
    if env_file:
        load_dotenv(env_file)

    bot_token = _require_setting("JELLYFIN_TELEGRAM_BOT_TOKEN", "BOT_TOKEN")
    allowed_user_ids = _parse_user_ids(_require_setting("JELLYFIN_TELEGRAM_ALLOWED_USER_IDS", "ALLOWED_USER_IDS"))
    routes = _parse_routes(_require_setting("JELLYFIN_TELEGRAM_ROUTES", "ROUTES"))
    default_route_raw = _optional_setting("JELLYFIN_TELEGRAM_DEFAULT_ROUTE", "DEFAULT_ROUTE")
    default_route = default_route_raw or None
    if default_route is not None and default_route not in routes:
        raise ValueError("DEFAULT_ROUTE must reference one of the configured routes.")

    temp_dir_raw = _optional_setting("JELLYFIN_TELEGRAM_TEMP_DIR", "TEMP_DIR") or "/tmp/jellyfin-telegram-bot"
    temp_dir = Path(temp_dir_raw).expanduser()
    if not temp_dir.is_absolute():
        raise ValueError("TEMP_DIR must be an absolute path.")

    log_level = (_optional_setting("JELLYFIN_TELEGRAM_LOG_LEVEL", "LOG_LEVEL") or "INFO").upper()
    return AppConfig(
        bot_token=bot_token,
        allowed_user_ids=allowed_user_ids,
        routes=routes,
        default_route=default_route,
        temp_dir=temp_dir,
        log_level=log_level,
    )


def _require_setting(primary: str, fallback: str) -> str:
    value = _optional_setting(primary, fallback)
    if not value:
        raise ValueError(f"Missing required environment variable: {primary}")
    return value


def _optional_setting(primary: str, fallback: str) -> str:
    return os.getenv(primary, os.getenv(fallback, "")).strip()


def _parse_user_ids(raw: str) -> frozenset[int]:
    user_ids: set[int] = set()
    for item in raw.split(","):
        value = item.strip()
        if not value:
            continue
        if not value.isdigit():
            raise ValueError("ALLOWED_USER_IDS must be a comma-separated list of numeric Telegram user IDs.")
        user_ids.add(int(value))
    if not user_ids:
        raise ValueError("ALLOWED_USER_IDS must contain at least one Telegram user ID.")
    return frozenset(user_ids)


def _parse_routes(raw: str) -> dict[str, Path]:
    routes: dict[str, Path] = {}
    for item in raw.split(";"):
        entry = item.strip()
        if not entry:
            continue
        if "=" not in entry:
            raise ValueError("ROUTES entries must use the format name=/absolute/path.")
        name, path_raw = entry.split("=", 1)
        route_name = name.strip().lower()
        if not ROUTE_NAME_RE.fullmatch(route_name):
            raise ValueError(f"Invalid route name: {route_name!r}")
        destination = Path(path_raw.strip()).expanduser()
        if not destination.is_absolute():
            raise ValueError(f"Route {route_name!r} must use an absolute path.")
        routes[route_name] = destination
    if not routes:
        raise ValueError("ROUTES must contain at least one route.")
    return routes
