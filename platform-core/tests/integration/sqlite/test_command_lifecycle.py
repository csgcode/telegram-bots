from __future__ import annotations

from datetime import UTC, datetime

import pytest

from telegram_bots.adapters.sqlite.migrations import MigrationRunner
from telegram_bots.adapters.sqlite.repositories import (
    SQLiteBotRegistrationRepository,
    SQLiteCommandRepository,
    SQLiteIdentityRepository,
)


@pytest.mark.integration
@pytest.mark.sqlite
def test_dispatcher_does_not_override_pinned_device(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=1001, display_name="alice")
    identities.create_device(device_id="mbp", key="mbp", name="MacBook")
    identities.create_device(device_id="mini", key="mini", name="MacMini")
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
        idempotency_key="k1",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
        device_id="mbp",
    )

    assert commands.transition_requested_to_accepted(command.id, device_id="mini") is False
    assert commands.transition_requested_to_accepted(command.id, device_id="mbp") is True


@pytest.mark.integration
@pytest.mark.sqlite
def test_terminal_transition_requires_current_lease(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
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
    command = commands.create_requested_command(
        idempotency_key="k1",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )

    assert commands.transition_requested_to_accepted(command.id, device_id="mbp") is True
    assert commands.transition_accepted_to_running(command.id, device_id="mbp", lease_token="lease-1") is True
    assert commands.expire_attempt_and_retry(command.id, attempt_no=1) == 2

    stale_complete = commands.transition_running_to_terminal(
        command_id=command.id,
        terminal_state="succeeded",
        device_id="mbp",
        attempt_no=1,
        lease_token="lease-1",
        finished_at=datetime.now(UTC),
    )
    assert stale_complete is False


@pytest.mark.integration
@pytest.mark.sqlite
def test_dispatcher_routing_replay_same_device_is_idempotent(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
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
    command = commands.create_requested_command(
        idempotency_key="k1",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )

    assert commands.transition_requested_to_accepted(command.id, device_id="mbp") is True
    assert commands.transition_requested_to_accepted(command.id, device_id="mbp") is True


@pytest.mark.integration
@pytest.mark.sqlite
def test_agent_claim_replay_same_lease_is_idempotent(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    bots = SQLiteBotRegistrationRepository(sqlite_test_db_path)
    commands = SQLiteCommandRepository(sqlite_test_db_path)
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
    command = commands.create_requested_command(
        idempotency_key="k1",
        app_id=app.id,
        requested_by_user_id=user.id,
        operation="codex.session.send_message",
        payload_json='{"text":"hello"}',
        origin_bot_key="codex_bot",
        origin_chat_id=42,
        origin_message_id=7,
    )
    assert commands.transition_requested_to_accepted(command.id, device_id="mbp") is True
    assert commands.transition_accepted_to_running(command.id, device_id="mbp", lease_token="lease-1") is True
    assert commands.transition_accepted_to_running(command.id, device_id="mbp", lease_token="lease-1") is True
    attempts = commands.list_attempts(command.id)
    assert len(attempts) == 1
