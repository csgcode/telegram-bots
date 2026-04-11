from __future__ import annotations

import pytest

from telegram_bots.adapters.telegram.sender import (
    RetriableTelegramSendError,
    TelegramSenderAdapter,
    TelegramSendError,
)


@pytest.mark.unit
def test_sender_error_semantics() -> None:
    class HealthyClient:
        def __init__(self) -> None:
            self.calls: list[tuple[int, str]] = []

        def send_message(self, *, chat_id: int, text: str):
            self.calls.append((chat_id, text))

    healthy = HealthyClient()
    TelegramSenderAdapter(client=healthy).send_text(chat_id=42, text="hello")
    assert healthy.calls == [(42, "hello")]

    class FlakyClient:
        def send_message(self, *_args, **_kwargs):
            raise TimeoutError("timeout")

    sender = TelegramSenderAdapter(client=FlakyClient())
    with pytest.raises(RetriableTelegramSendError):
        sender.send_text(chat_id=42, text="hello")

    class BrokenClient:
        def send_message(self, *_args, **_kwargs):
            raise RuntimeError("bad request")

    sender = TelegramSenderAdapter(client=BrokenClient())
    with pytest.raises(TelegramSendError):
        sender.send_text(chat_id=42, text="hello")
