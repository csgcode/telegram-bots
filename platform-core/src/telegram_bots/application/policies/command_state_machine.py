from __future__ import annotations

from dataclasses import dataclass


TERMINAL_STATES = {"succeeded", "failed", "cancelled", "expired"}


class InvalidTransitionError(ValueError):
    pass


@dataclass
class AttemptState:
    attempt_no: int
    leased_by_device_id: str | None
    lease_token: str | None
    status: str


@dataclass
class CommandStateMachine:
    state: str
    attempts: list[AttemptState]

    def transition_to_accepted(self, actor: str) -> None:
        if actor != "dispatcher" or self.state != "requested":
            raise InvalidTransitionError("Only dispatcher can move requested -> accepted.")
        self.state = "accepted"

    def transition_to_running(self, actor: str, lease_token: str, device_id: str) -> None:
        if actor != "agent" or self.state != "accepted":
            raise InvalidTransitionError("Only agent can move accepted -> running.")
        if not lease_token:
            raise InvalidTransitionError("lease_token is required for running transition.")
        attempt_no = len(self.attempts) + 1
        self.attempts.append(
            AttemptState(
                attempt_no=attempt_no,
                leased_by_device_id=device_id,
                lease_token=lease_token,
                status="running",
            )
        )
        self.state = "running"

    def expire_attempt_and_prepare_retry(self, actor: str, attempt_no: int) -> None:
        if actor != "reaper" or self.state != "running":
            raise InvalidTransitionError("Only reaper can expire running attempts.")
        matching_attempt = next((attempt for attempt in self.attempts if attempt.attempt_no == attempt_no), None)
        if matching_attempt is None or matching_attempt.status != "running":
            raise InvalidTransitionError("Attempt not found or not running.")
        matching_attempt.status = "expired"
        self.state = "accepted"

    def transition_terminal(
        self, actor: str, target_state: str, device_id: str, attempt_no: int, lease_token: str
    ) -> None:
        if target_state not in TERMINAL_STATES:
            raise InvalidTransitionError("Invalid terminal state.")
        if self.state in TERMINAL_STATES:
            raise InvalidTransitionError("Terminal states reject further transitions.")
        if actor != "agent" or self.state != "running":
            raise InvalidTransitionError("Only running agent can set terminal state.")
        attempt = next((item for item in self.attempts if item.attempt_no == attempt_no), None)
        if attempt is None:
            raise InvalidTransitionError("Attempt not found.")
        if attempt.status != "running" or attempt.leased_by_device_id != device_id or attempt.lease_token != lease_token:
            raise InvalidTransitionError("Attempt lease ownership mismatch.")
        attempt.status = target_state
        self.state = target_state
