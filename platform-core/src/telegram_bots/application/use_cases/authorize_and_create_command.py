from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from telegram_bots.application.policies.authorization_policy import AuthorizationPolicy
from telegram_bots.core.permissions import APP_ADMIN, APP_INVOKE


class CommandCreator(Protocol):
    def create_or_get_requested_command(
        self,
        idempotency_key: str,
        app_id: int,
        requested_by_user_id: int,
        operation: str,
        payload_json: str,
        origin_bot_key: str,
        origin_chat_id: int,
        origin_message_id: int,
        device_id: str | None = None,
    ): ...


class AuditSink(Protocol):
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
class OriginBotContext:
    bot_key: str
    bot_type: str
    app_id: int | None
    enabled: bool


@dataclass(frozen=True)
class CreateCommandInput:
    telegram_user_id: int
    app_id: int | None
    operation: str
    idempotency_key: str
    payload_json: str
    origin_bot: OriginBotContext
    origin_chat_id: int
    origin_message_id: int
    device_id: str | None = None


class AuthorizationError(PermissionError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class AuthorizeAndCreateCommand:
    def __init__(
        self,
        policy: AuthorizationPolicy,
        command_creator: CommandCreator,
        audit_sink: AuditSink,
    ) -> None:
        self.policy = policy
        self.command_creator = command_creator
        self.audit_sink = audit_sink

    def execute(self, command_input: CreateCommandInput):
        bot = command_input.origin_bot
        if not bot.enabled or bot.bot_type != "app" or bot.app_id is None:
            self.audit_sink.append_audit_event(
                actor_user_id=None,
                action=f"app.command:{command_input.operation}",
                reason="invalid_origin_bot",
                target_type="bot",
                target_id=bot.bot_key,
            )
            raise AuthorizationError("invalid_origin_bot")

        app_id = bot.app_id if command_input.app_id is None else command_input.app_id
        if app_id != bot.app_id:
            self.audit_sink.append_audit_event(
                actor_user_id=None,
                action=f"app.command:{command_input.operation}",
                reason="origin_bot_app_mismatch",
                target_type="bot",
                target_id=bot.bot_key,
            )
            raise AuthorizationError("origin_bot_app_mismatch")

        decision = self.policy.authorize(
            telegram_user_id=command_input.telegram_user_id,
            required_permission=APP_INVOKE,
            action=f"app.command:{command_input.operation}",
            app_id=app_id,
            target_type="app",
            target_id=str(app_id),
        )
        if not decision.allowed or decision.user_id is None:
            raise AuthorizationError(decision.reason)

        if command_input.device_id is not None:
            device_override = self.policy.authorize(
                telegram_user_id=command_input.telegram_user_id,
                required_permission=APP_ADMIN,
                action=f"app.command.device_override:{command_input.operation}",
                app_id=app_id,
                target_type="device",
                target_id=command_input.device_id,
            )
            if not device_override.allowed:
                raise AuthorizationError(device_override.reason)

        return self.command_creator.create_or_get_requested_command(
            idempotency_key=command_input.idempotency_key,
            app_id=app_id,
            requested_by_user_id=decision.user_id,
            operation=command_input.operation,
            payload_json=command_input.payload_json,
            origin_bot_key=bot.bot_key,
            origin_chat_id=command_input.origin_chat_id,
            origin_message_id=command_input.origin_message_id,
            device_id=command_input.device_id,
        )
