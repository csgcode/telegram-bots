from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class User:
    id: int
    telegram_user_id: int
    display_name: str
    status: str


@dataclass(frozen=True)
class Group:
    id: int
    name: str
    status: str


@dataclass(frozen=True)
class App:
    id: int
    key: str
    name: str
    status: str


@dataclass(frozen=True)
class BotRegistration:
    id: int
    bot_key: str
    bot_type: str
    telegram_username: str
    app_id: int | None
    governance_scope: str | None
    enabled: bool
    token_ref: str


@dataclass(frozen=True)
class Command:
    id: str
    idempotency_key: str
    app_id: int
    requested_by_user_id: int
    device_id: str | None
    operation: str
    payload_json: str
    state: str
    origin_bot_key: str
    origin_chat_id: int
    origin_message_id: int


@dataclass(frozen=True)
class CommandAttempt:
    id: int
    command_id: str
    attempt_no: int
    leased_by_device_id: str | None
    lease_token: str | None
    started_at: datetime
    finished_at: datetime | None
    error_json: str | None


@dataclass(frozen=True)
class CodexSession:
    id: str
    app_id: int
    user_id: int
    chat_id: int
    device_id: str
    external_session_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None
