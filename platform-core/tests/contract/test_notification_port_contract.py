from __future__ import annotations

import pytest

from telegram_bots.adapters.queue.in_memory_notification import InMemoryNotificationPort
from telegram_bots.application.ports.notification_port import Notification


@pytest.mark.unit
def test_notification_delivery_contract() -> None:
    port = InMemoryNotificationPort()

    receipt = port.deliver(
        Notification(
            bot_key="codex_bot",
            chat_id=42,
            text="done",
            correlation_id="cmd-1",
        )
    )

    assert receipt.accepted is True
    assert receipt.delivery_id.startswith("delivery-")
    assert len(port.deliveries) == 1
