from pathlib import Path

from jellyfin_telegram_bot.config import _optional_setting, _parse_routes, _parse_user_ids


def test_parse_user_ids() -> None:
    assert _parse_user_ids("1, 2,3") == frozenset({1, 2, 3})


def test_parse_routes() -> None:
    assert _parse_routes("movies=/tmp/movies;shows=/tmp/shows") == {
        "movies": Path("/tmp/movies"),
        "shows": Path("/tmp/shows"),
    }


def test_optional_setting_prefers_namespaced_env(monkeypatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "legacy")
    monkeypatch.setenv("JELLYFIN_TELEGRAM_BOT_TOKEN", "namespaced")

    assert _optional_setting("JELLYFIN_TELEGRAM_BOT_TOKEN", "BOT_TOKEN") == "namespaced"
