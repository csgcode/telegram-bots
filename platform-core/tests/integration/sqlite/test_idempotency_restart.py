from __future__ import annotations

import sqlite3

import pytest

from telegram_bots.adapters.sqlite.migrations import MigrationRunner
from telegram_bots.adapters.sqlite.repositories import (
    IdempotencyConflictError,
    SQLiteBotRegistrationRepository,
    SQLiteCommandRepository,
    SQLiteIdentityRepository,
)


@pytest.mark.integration
@pytest.mark.sqlite
def test_duplicate_update_after_restart_returns_same_command(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    bots.register_bot(
        bot_key="codex_bot",
        bot_type="app",
        telegram_username="codex_robot",
        app_id=app.id,
        governance_scope=None,
        enabled=True,
        token_ref="secret://bot/codex",
    )

    repo_1 = SQLiteCommandRepository(sqlite_test_db_path)
    first = repo_1.create_or_get_requested_command(
        idempotency_key="123:7:codex_bot:codex.session.send_message",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )

    repo_2 = SQLiteCommandRepository(sqlite_test_db_path)
    second = repo_2.create_or_get_requested_command(
        idempotency_key="123:7:codex_bot:codex.session.send_message",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )

    assert second.id == first.id
    assert second.payload_json == first.payload_json
    with sqlite3.connect(sqlite_test_db_path) as conn:
        row = conn.execute("SELECT COUNT(*) FROM commands WHERE idempotency_key = ?", (first.idempotency_key,)).fetchone()
    assert row is not None
    assert row[0] == 1


@pytest.mark.integration
@pytest.mark.sqlite
def test_duplicate_update_with_different_payload_raises_conflict(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    bots.register_bot(
        bot_key="codex_bot",
        bot_type="app",
        telegram_username="codex_robot",
        app_id=app.id,
        governance_scope=None,
        enabled=True,
        token_ref="secret://bot/codex",
    )
    repo = SQLiteCommandRepository(sqlite_test_db_path)
    repo.create_or_get_requested_command(
        idempotency_key="123:7:codex_bot:codex.session.send_message",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )

    with pytest.raises(IdempotencyConflictError):
        repo.create_or_get_requested_command(
            idempotency_key="123:7:codex_bot:codex.session.send_message",
            app_id=app.id,
            requested_by_user_id=user.id,
            operation="codex.session.send_message",
            payload_json='{"text":"different"}',
            origin_bot_key="codex_bot",
            origin_chat_id=42,
            origin_message_id=7,
        )


@pytest.mark.integration
@pytest.mark.sqlite
def test_duplicate_update_after_dispatch_assignment_still_returns_same_command(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    identities.create_device(device_id="mbp", key="mbp", name="MacBook")
    bots.register_bot(
        bot_key="codex_bot",
        bot_type="app",
        telegram_username="codex_robot",
        app_id=app.id,
        governance_scope=None,
        enabled=True,
        token_ref="secret://bot/codex",
    )
    repo = SQLiteCommandRepository(sqlite_test_db_path)
    first = repo.create_or_get_requested_command(
        idempotency_key="dupe-key",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
        device_id=None,
    )
    assert repo.transition_requested_to_accepted(first.id, device_id="mbp") is True

    replay = repo.create_or_get_requested_command(
        idempotency_key="dupe-key",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
        device_id=None,
    )
    assert replay.id == first.id
