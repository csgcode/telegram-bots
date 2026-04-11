from __future__ import annotations

import sqlite3

import pytest

from telegram_bots.adapters.sqlite.connection import execute_write_with_retry


@pytest.mark.integration
@pytest.mark.sqlite
def test_write_lock_retry_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def flaky_write(_conn: sqlite3.Connection) -> int:
        calls["count"] += 1
        if calls["count"] < 3:
            raise sqlite3.OperationalError("database is locked")
        return 99

    monkeypatch.setattr("telegram_bots.adapters.sqlite.connection.sleep", lambda *_args, **_kwargs: None)
    result = execute_write_with_retry(sqlite3.connect(":memory:"), flaky_write, max_retries=3)

    assert result == 99
    assert calls["count"] == 3


@pytest.mark.integration
@pytest.mark.sqlite
def test_retry_rolls_back_partial_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE writes (id INTEGER PRIMARY KEY AUTOINCREMENT, value TEXT NOT NULL)")
    conn.commit()

    calls = {"count": 0}

    def flaky_write(c: sqlite3.Connection) -> int:
        calls["count"] += 1
        c.execute("INSERT INTO writes(value) VALUES ('x')")
        if calls["count"] == 1:
            raise sqlite3.OperationalError("database is locked")
        return c.execute("SELECT COUNT(*) FROM writes").fetchone()[0]

    monkeypatch.setattr("telegram_bots.adapters.sqlite.connection.sleep", lambda *_args, **_kwargs: None)
    row_count = execute_write_with_retry(conn, flaky_write, max_retries=2)
    conn.commit()

    assert row_count == 1
