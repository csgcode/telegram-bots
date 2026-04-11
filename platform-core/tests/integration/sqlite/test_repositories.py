from __future__ import annotations

from datetime import UTC, datetime
import sqlite3

import pytest

from telegram_bots.adapters.sqlite.migrations import MigrationRunner
from telegram_bots.adapters.sqlite.repositories import (
    SQLiteBotRegistrationRepository,
    SQLiteCommandRepository,
    SQLiteIdentityRepository,
    SQLiteSessionRepository,
)


@pytest.mark.integration
@pytest.mark.sqlite
def test_user_group_membership_crud(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)

    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    group = identities.create_group(name="friends")
    identities.add_user_to_group(user.id, group.id)
    identities.add_user_to_group(user.id, group.id)

    fetched_user = identities.get_user_by_telegram_id(1001)
    assert fetched_user is not None
    assert fetched_user.id == user.id
    assert identities.list_group_ids_for_user(user.id) == [group.id]


@pytest.mark.integration
@pytest.mark.sqlite
def test_bot_registration_lookup_by_bot_key(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)

    registration = bots.register_bot(
        bot_key="codex_bot",
        bot_type="app",
        telegram_username="codex_robot",
        app_id=app.id,
        governance_scope=None,
        enabled=True,
        token_ref="secret://bot/codex",
    )

    fetched = bots.get_by_bot_key("codex_bot")
    assert fetched is not None
    assert fetched.id == registration.id
    assert fetched.app_id == app.id


@pytest.mark.integration
@pytest.mark.sqlite
def test_command_and_attempt_persistence(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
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

    command = commands.create_requested_command(
        idempotency_key="1:2:codex_bot:codex.session.send_message",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )
    attempt = commands.create_attempt(
        command_id=command.id,
        attempt_no=1,
        leased_by_device_id=None,
        lease_token=None,
        started_at=datetime.now(UTC),
    )

    fetched_command = commands.get_by_id(command.id)
    fetched_by_idempotency = commands.get_by_idempotency_key("1:2:codex_bot:codex.session.send_message")
    attempts = commands.list_attempts(command.id)

    assert fetched_command is not None
    assert fetched_command.id == command.id
    assert fetched_by_idempotency is not None
    assert fetched_by_idempotency.id == command.id
    assert fetched_command.origin_bot_key == "codex_bot"
    assert attempts == [attempt]


@pytest.mark.integration
@pytest.mark.sqlite
def test_codex_session_lifecycle(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    sessions = SQLiteSessionRepository(sqlite_test_db_path)

    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    identities.create_device(device_id="mbp", key="mbp", name="MacBook")
    session = sessions.create_codex_session(
        app_id=app.id,
        user_id=user.id,
        chat_id=42,
        device_id="mbp",
        external_session_id="codex-1",
        status="active",
    )

    sessions.update_codex_session_status(session.id, "closed")
    fetched = sessions.get_codex_session(session.id)

    assert fetched is not None
    assert fetched.status == "closed"
    assert fetched.closed_at is not None


@pytest.mark.integration
@pytest.mark.sqlite
def test_command_origin_requires_registered_bot(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")

    with pytest.raises(sqlite3.IntegrityError):
        commands.create_requested_command(
            idempotency_key="x:y:codex_bot:op",
            app_id=app.id,
            requested_by_user_id=user.id,
            operation="codex.session.send_message",
            payload_json='{"text":"hello"}',
            origin_bot_key="codex_bot",
            origin_chat_id=42,
            origin_message_id=7,
        )
