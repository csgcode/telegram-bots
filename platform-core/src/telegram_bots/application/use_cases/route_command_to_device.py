from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class DispatcherCommandRepository(Protocol):
    def transition_requested_to_accepted(self, command_id: str, device_id: str) -> bool: ...


@dataclass(frozen=True)
class RouteCommandInput:
    command_id: str
    device_id: str


class RouteCommandToDevice:
    def __init__(self, command_repository: DispatcherCommandRepository) -> None:
        self.command_repository = command_repository

    def execute(self, route_input: RouteCommandInput) -> bool:
        return self.command_repository.transition_requested_to_accepted(
            command_id=route_input.command_id,
            device_id=route_input.device_id,
        )
