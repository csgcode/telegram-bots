from __future__ import annotations

import pytest

from telegram_bots.application.policies.command_state_machine import CommandStateMachine, InvalidTransitionError


@pytest.mark.unit
def test_requested_to_accepted_by_dispatcher() -> None:
    machine = CommandStateMachine(state="requested", attempts=[])

    machine.transition_to_accepted(actor="dispatcher")

    assert machine.state == "accepted"


@pytest.mark.unit
def test_agent_lease_cas_to_running() -> None:
    machine = CommandStateMachine(state="accepted", attempts=[])

    machine.transition_to_running(actor="agent", lease_token="lease-1", device_id="mbp")

    assert machine.state == "running"
    assert len(machine.attempts) == 1
    assert machine.attempts[0].lease_token == "lease-1"
    assert machine.attempts[0].leased_by_device_id == "mbp"


@pytest.mark.unit
def test_expired_attempt_creates_retry_attempt() -> None:
    machine = CommandStateMachine(state="accepted", attempts=[])
    machine.transition_to_running(actor="agent", lease_token="lease-1", device_id="mbp")

    machine.expire_attempt_and_prepare_retry(actor="reaper", attempt_no=1)

    assert machine.state == "accepted"
    assert len(machine.attempts) == 1
    assert machine.attempts[0].status == "expired"
    machine.transition_to_running(actor="agent", lease_token="lease-2", device_id="mbp")
    assert len(machine.attempts) == 2
    assert machine.attempts[1].attempt_no == 2
    assert machine.attempts[1].status == "running"


@pytest.mark.unit
def test_terminal_state_rejects_transitions() -> None:
    machine = CommandStateMachine(state="succeeded", attempts=[])

    with pytest.raises(InvalidTransitionError):
        machine.transition_to_accepted(actor="dispatcher")


@pytest.mark.unit
def test_terminal_transition_requires_current_lease_owner() -> None:
    machine = CommandStateMachine(state="accepted", attempts=[])
    machine.transition_to_running(actor="agent", lease_token="lease-1", device_id="mbp")

    with pytest.raises(InvalidTransitionError):
        machine.transition_terminal(
            actor="agent",
            target_state="succeeded",
            device_id="mbp",
            attempt_no=1,
            lease_token="stale-lease",
        )
