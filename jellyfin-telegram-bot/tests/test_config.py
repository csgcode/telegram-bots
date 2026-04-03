from pathlib import Path

from jellyfin_telegram_bot.config import _parse_routes, _parse_user_ids


def test_parse_user_ids() -> None:
    assert _parse_user_ids("1, 2,3") == frozenset({1, 2, 3})


def test_parse_routes() -> None:
    assert _parse_routes("movies=/tmp/movies;shows=/tmp/shows") == {
        "movies": Path("/tmp/movies"),
        "shows": Path("/tmp/shows"),
    }
