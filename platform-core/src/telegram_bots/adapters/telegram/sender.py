from __future__ import annotations


class TelegramSendError(RuntimeError):
    pass


class RetriableTelegramSendError(TelegramSendError):
    pass


class TelegramSenderAdapter:
    def __init__(self, client: object) -> None:
        self.client = client

    def send_text(self, chat_id: int, text: str) -> None:
        try:
            self.client.send_message(chat_id=chat_id, text=text)
        except TimeoutError as exc:
            raise RetriableTelegramSendError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise TelegramSendError(str(exc)) from exc
