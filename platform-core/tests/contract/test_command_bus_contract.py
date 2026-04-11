from __future__ import annotations

from datetime import UTC, datetime, timedelta
import sqlite3

import pytest

from telegram_bots.adapters.sqlite.migrations import MigrationRunner
from telegram_bots.adapters.sqlite.queue import SQLiteCommandBus


@pytest.mark.integration
@pytest.mark.sqlite
def test_publish_consume_ack_contract(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    bus = SQLiteCommandBus(sqlite_test_db_path)

    message_id = bus.publish(topic="commands.requested", payload_json='{"command_id":"c1"}')
    messages = bus.consume_pending(limit=10)
    assert [msg.id for msg in messages] == [message_id]
    assert messages[0].topic == "commands.requested"
    assert messages[0].claim_token
    assert bus.consume_pending(limit=10) == []

    bus.ack(message_id, messages[0].claim_token)
    assert bus.consume_pending(limit=10) == []


@pytest.mark.integration
@pytest.mark.sqlite
def test_publish_reclaim_and_ack_ownership_contract(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    bus = SQLiteCommandBus(sqlite_test_db_path)
    message_id = bus.publish(topic="commands.requested", payload_json='{"command_id":"c1"}')
    claimed = bus.consume_pending(limit=1)
    assert len(claimed) == 1

    with pytest.raises(ValueError):
        bus.ack(message_id, "invalid-token")

    stale_time = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    with sqlite3.connect(sqlite_test_db_path) as conn:
        conn.execute("UPDATE queue_messages SET claimed_at = ? WHERE id = ?", (stale_time, message_id))
        conn.commit()

    reclaimed = bus.consume_pending(limit=1, inflight_timeout_seconds=1)
    assert len(reclaimed) == 1
    assert reclaimed[0].id == message_id
