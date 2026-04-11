from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Notification:
    bot_key: str
    chat_id: int
    text: str
    correlation_id: str


@dataclass(frozen=True)
class NotificationReceipt:
    accepted: bool
    delivery_id: str


class NotificationPort(Protocol):
    def deliver(self, notification: Notification) -> NotificationReceipt: ...
