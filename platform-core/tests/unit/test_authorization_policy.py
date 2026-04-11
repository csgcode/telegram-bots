from __future__ import annotations

from dataclasses import dataclass

import pytest

from telegram_bots.application.policies.authorization_policy import AuthorizationPolicy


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


@pytest.mark.unit
def test_unknown_user_denied_and_audited() -> None:
    repo = FakeAuthorizationRepository()
    policy = AuthorizationPolicy(repo)

    decision = policy.authorize(
        telegram_user_id=101,
        required_permission="app.invoke",
        action="app.command",
        app_id=1,
    )

    assert decision.allowed is False
    assert decision.reason == "unknown_user"
    assert repo.audit_events[-1]["reason"] == "unknown_user"


@pytest.mark.unit
def test_disabled_user_denied_and_audited() -> None:
    repo = FakeAuthorizationRepository()
    repo.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="disabled")
    policy = AuthorizationPolicy(repo)

    decision = policy.authorize(
        telegram_user_id=101,
        required_permission="app.invoke",
        action="app.command",
        app_id=1,
    )

    assert decision.allowed is False
    assert decision.reason == "disabled_user"
    assert repo.audit_events[-1]["reason"] == "disabled_user"
    assert repo.audit_events[-1]["actor_user_id"] == 1


@pytest.mark.unit
def test_group_only_grant_allows_invoke() -> None:
    repo = FakeAuthorizationRepository()
    repo.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    repo.permissions[(1, 1)] = {"app.invoke"}
    policy = AuthorizationPolicy(repo)

    decision = policy.authorize(
        telegram_user_id=101,
        required_permission="app.invoke",
        action="app.command",
        app_id=1,
    )

    assert decision.allowed is True
    assert decision.reason == "allowed"
    assert repo.audit_events == []


@pytest.mark.unit
def test_platform_admin_required_for_control_actions() -> None:
    repo = FakeAuthorizationRepository()
    repo.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    policy = AuthorizationPolicy(repo)

    denied = policy.authorize(
        telegram_user_id=101,
        required_permission="platform.admin",
        action="control.manage_users",
        app_id=None,
    )
    assert denied.allowed is False
    assert denied.reason == "missing_permission"

    repo.permissions[(1, None)] = {"platform.admin"}
    allowed = policy.authorize(
        telegram_user_id=101,
        required_permission="platform.admin",
        action="control.manage_users",
        app_id=None,
    )
    assert allowed.allowed is True


@pytest.mark.unit
def test_missing_permission_denied_reason() -> None:
    repo = FakeAuthorizationRepository()
    repo.users_by_telegram_id[101] = FakeUser(id=1, telegram_user_id=101, status="active")
    policy = AuthorizationPolicy(repo)

    decision = policy.authorize(
        telegram_user_id=101,
        required_permission="app.admin",
        action="app.manage",
        app_id=1,
    )

    assert decision.allowed is False
    assert decision.reason == "missing_permission"
    assert repo.audit_events[-1]["action"] == "app.manage"
