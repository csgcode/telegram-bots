from __future__ import annotations

from telegram_bots.application.ports.notification_port import Notification, NotificationReceipt


class InMemoryNotificationPort:
    def __init__(self) -> None:
        self.deliveries: list[Notification] = []

    def deliver(self, notification: Notification) -> NotificationReceipt:
        self.deliveries.append(notification)
        return NotificationReceipt(accepted=True, delivery_id=f"delivery-{len(self.deliveries)}")
