from __future__ import annotations

from dataclasses import dataclass

import pytest

from telegram_bots.application.policies.authorization_policy import AuthorizationPolicy
from telegram_bots.application.use_cases.authorize_and_admin_action import (
    AdminActionInput,
    AuthorizeAndAdminAction,
)
from telegram_bots.application.use_cases.authorize_and_create_command import (
    AuthorizationError,
    AuthorizeAndCreateCommand,
    CreateCommandInput,
    OriginBotContext,
)


@dataclass(frozen=True)
class FakeUser:
    id: int
    telegram_user_id: int
    status: str


class FakeAuthorizationRepository:
    def __init__(self) -> None:
        self.users_by_telegram_id: dict[int, FakeUser] = {}
        self.permissions: dict[tuple[int, int | None], set[str]] = {}
        self.audit_events: list[dict[str, object | None]] = []

    def get_user_by_telegram_id(self, telegram_user_id: int) -> FakeUser | None:
        return self.users_by_telegram_id.get(telegram_user_id)

    def get_effective_permissions(self, user_id: int, app_id: int | None) -> set[str]:
        return self.permissions.get((user_id, app_id), set())

    def append_audit_event(
        self,
        actor_user_id: int | None,
        action: str,
        reason: str,
        target_type: str | None = None,
        target_id: str | None = None,
        redacted_payload_json: str | None = None,
    ) -> None:
        self.audit_events.append(
            {
                "actor_user_id": actor_user_id,
                "action": action,
                "reason": reason,
                "target_type": target_type,
                "target_id": target_id,
                "redacted_payload_json": redacted_payload_json,
            }
        )


class FakeCommandCreator:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def create_or_get_requested_command(self, **kwargs):
        self.calls.append(kwargs)
        return {"id": "command-1", **kwargs}


@pytest.mark.unit
def test_authorize_and_create_command_denied() -> None:
    repository = FakeAuthorizationRepository()
    policy = AuthorizationPolicy(repository)
    creator = FakeCommandCreator()
    use_case = AuthorizeAndCreateCommand(policy, creator, repository)

    with pytest.raises(AuthorizationError) as exc_info:
        use_case.execute(
            CreateCommandInput(
                telegram_user_id=101,
                app_id=1,
                operation="codex.session.send_message",
                idempotency_key="k1",
                payload_json='{"text":"hello"}',
                origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="app", app_id=1, enabled=True),
                origin_chat_id=42,
                origin_message_id=7,
            )
        )

    assert exc_info.value.reason == "unknown_user"
    assert creator.calls == []


@pytest.mark.unit
def test_authorize_and_create_command_allowed() -> None:
    repository = FakeAuthorizationRepository()
    repository.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    repository.permissions[(1, 1)] = {"app.invoke"}
    policy = AuthorizationPolicy(repository)
    creator = FakeCommandCreator()
    use_case = AuthorizeAndCreateCommand(policy, creator, repository)

    result = use_case.execute(
        CreateCommandInput(
            telegram_user_id=101,
            app_id=1,
            operation="codex.session.send_message",
            idempotency_key="k1",
            payload_json='{"text":"hello"}',
            origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="app", app_id=1, enabled=True),
            origin_chat_id=42,
            origin_message_id=7,
        )
    )

    assert result["requested_by_user_id"] == 1
    assert len(creator.calls) == 1


@pytest.mark.unit
def test_authorize_and_create_command_rejects_cross_app_bot_spoof() -> None:
    repository = FakeAuthorizationRepository()
    repository.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    repository.permissions[(1, 1)] = {"app.invoke"}
    policy = AuthorizationPolicy(repository)
    creator = FakeCommandCreator()
    use_case = AuthorizeAndCreateCommand(policy, creator, repository)

    with pytest.raises(AuthorizationError) as exc_info:
        use_case.execute(
            CreateCommandInput(
                telegram_user_id=101,
                app_id=1,
                operation="codex.session.send_message",
                idempotency_key="k1",
                payload_json='{"text":"hello"}',
                origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="app", app_id=2, enabled=True),
                origin_chat_id=42,
                origin_message_id=7,
            )
        )

    assert exc_info.value.reason == "origin_bot_app_mismatch"


@pytest.mark.unit
def test_authorize_and_create_command_device_override_requires_admin() -> None:
    repository = FakeAuthorizationRepository()
    repository.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    repository.permissions[(1, 1)] = {"app.invoke"}
    policy = AuthorizationPolicy(repository)
    creator = FakeCommandCreator()
    use_case = AuthorizeAndCreateCommand(policy, creator, repository)

    with pytest.raises(AuthorizationError) as exc_info:
        use_case.execute(
            CreateCommandInput(
                telegram_user_id=101,
                app_id=1,
                operation="codex.session.send_message",
                idempotency_key="k1",
                payload_json='{"text":"hello"}',
                origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="app", app_id=1, enabled=True),
                origin_chat_id=42,
                origin_message_id=7,
                device_id="mbp",
            )
        )
    assert exc_info.value.reason == "missing_permission"

    repository.permissions[(1, 1)] = {"app.invoke", "app.admin"}
    result = use_case.execute(
        CreateCommandInput(
            telegram_user_id=101,
            app_id=1,
            operation="codex.session.send_message",
            idempotency_key="k2",
            payload_json='{"text":"hello"}',
            origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="app", app_id=1, enabled=True),
            origin_chat_id=42,
            origin_message_id=7,
            device_id="mbp",
        )
    )
    assert result["device_id"] == "mbp"


@pytest.mark.unit
def test_authorize_and_create_command_invalid_origin_audited() -> None:
    repository = FakeAuthorizationRepository()
    policy = AuthorizationPolicy(repository)
    creator = FakeCommandCreator()
    use_case = AuthorizeAndCreateCommand(policy, creator, repository)

    with pytest.raises(AuthorizationError) as exc_info:
        use_case.execute(
            CreateCommandInput(
                telegram_user_id=101,
                app_id=1,
                operation="codex.session.send_message",
                idempotency_key="k1",
                payload_json='{"text":"hello"}',
                origin_bot=OriginBotContext(bot_key="codex_bot", bot_type="governance", app_id=None, enabled=False),
                origin_chat_id=42,
                origin_message_id=7,
            )
        )

    assert exc_info.value.reason == "invalid_origin_bot"
    assert repository.audit_events[-1]["reason"] == "invalid_origin_bot"


@pytest.mark.unit
def test_authorize_and_admin_action_uses_platform_admin() -> None:
    repository = FakeAuthorizationRepository()
    repository.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    policy = AuthorizationPolicy(repository)
    use_case = AuthorizeAndAdminAction(policy)

    denied = use_case.execute(
        AdminActionInput(
            telegram_user_id=101,
            action="control.manage_groups",
            target_type="group",
            target_id="10",
        )
    )
    assert denied.allowed is False
    assert denied.reason == "missing_permission"

    repository.permissions[(1, None)] = {"platform.admin"}
    allowed = use_case.execute(
        AdminActionInput(
            telegram_user_id=101,
            action="control.manage_groups",
            target_type="group",
            target_id="10",
        )
    )
    assert allowed.allowed is True
