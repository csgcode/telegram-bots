from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class BusMessage:
    id: int
    topic: str
    payload_json: str
    claim_token: str


class CommandBus(Protocol):
    def publish(self, topic: str, payload_json: str) -> int: ...

    def consume_pending(self, limit: int) -> list[BusMessage]: ...

    def ack(self, message_id: int, claim_token: str) -> None: ...
