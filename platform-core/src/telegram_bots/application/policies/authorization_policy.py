from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class PolicyUser(Protocol):
    id: int
    status: str


class AuthorizationRepository(Protocol):
    def get_user_by_telegram_id(self, telegram_user_id: int) -> PolicyUser | None: ...

    def get_effective_permissions(self, user_id: int, app_id: int | None) -> set[str]: ...

    def append_audit_event(
        self,
        actor_user_id: int | None,
        action: str,
        reason: str,
        target_type: str | None = None,
        target_id: str | None = None,
        redacted_payload_json: str | None = None,
    ) -> None: ...


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str
    user_id: int | None


class AuthorizationPolicy:
    def __init__(self, repository: AuthorizationRepository) -> None:
        self.repository = repository

    def authorize(
        self,
        telegram_user_id: int,
        required_permission: str,
        action: str,
        app_id: int | None,
        target_type: str | None = None,
        target_id: str | None = None,
    ) -> AuthorizationDecision:
        user = self.repository.get_user_by_telegram_id(telegram_user_id)
        if user is None:
            self.repository.append_audit_event(
                actor_user_id=None,
                action=action,
                reason="unknown_user",
                target_type=target_type,
                target_id=target_id,
            )
            return AuthorizationDecision(allowed=False, reason="unknown_user", user_id=None)

        if user.status != "active":
            self.repository.append_audit_event(
                actor_user_id=user.id,
                action=action,
                reason="disabled_user",
                target_type=target_type,
                target_id=target_id,
            )
            return AuthorizationDecision(allowed=False, reason="disabled_user", user_id=user.id)

        permissions = self.repository.get_effective_permissions(user_id=user.id, app_id=app_id)
        if required_permission not in permissions:
            self.repository.append_audit_event(
                actor_user_id=user.id,
                action=action,
                reason="missing_permission",
                target_type=target_type,
                target_id=target_id,
            )
            return AuthorizationDecision(allowed=False, reason="missing_permission", user_id=user.id)

        return AuthorizationDecision(allowed=True, reason="allowed", user_id=user.id)
