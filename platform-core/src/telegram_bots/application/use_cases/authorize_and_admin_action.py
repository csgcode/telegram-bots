from __future__ import annotations

from dataclasses import dataclass

from telegram_bots.application.policies.authorization_policy import AuthorizationDecision, AuthorizationPolicy
from telegram_bots.core.permissions import PLATFORM_ADMIN


@dataclass(frozen=True)
class AdminActionInput:
    telegram_user_id: int
    action: str
    target_type: str | None = None
    target_id: str | None = None


class AuthorizeAndAdminAction:
    def __init__(self, policy: AuthorizationPolicy) -> None:
        self.policy = policy

    def execute(self, admin_input: AdminActionInput) -> AuthorizationDecision:
        return self.policy.authorize(
            telegram_user_id=admin_input.telegram_user_id,
            required_permission=PLATFORM_ADMIN,
            action=admin_input.action,
            app_id=None,
            target_type=admin_input.target_type,
            target_id=admin_input.target_id,
        )
