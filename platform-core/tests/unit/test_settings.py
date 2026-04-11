from __future__ import annotations

import pytest

from telegram_bots.config.settings import SettingsError, load_settings


pytestmark = pytest.mark.unit


def test_required_settings_validation_missing_sqlite_db_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TELEGRAM_BOTS_SQLITE_DB_PATH", raising=False)

    with pytest.raises(SettingsError, match="TELEGRAM_BOTS_SQLITE_DB_PATH"):
        load_settings()


def test_required_settings_validation_accepts_sqlite_db_path(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    db_path = tmp_path / "platform.sqlite3"
    monkeypatch.setenv("TELEGRAM_BOTS_SQLITE_DB_PATH", str(db_path))

    settings = load_settings()

    assert settings.sqlite_db_path == db_path.resolve()


def test_required_settings_validation_expands_user_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOTS_SQLITE_DB_PATH", "~/platform.sqlite3")

    settings = load_settings()

    assert settings.sqlite_db_path.is_absolute()
    assert str(settings.sqlite_db_path).startswith(str(settings.sqlite_db_path.home()))


def test_required_settings_validation_rejects_relative_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOTS_SQLITE_DB_PATH", "relative/path.sqlite3")

    with pytest.raises(SettingsError, match="absolute path"):
        load_settings()
