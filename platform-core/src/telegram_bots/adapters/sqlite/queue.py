from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from telegram_bots.adapters.sqlite.connection import connect_sqlite, execute_write_with_retry
from telegram_bots.application.ports.command_bus import BusMessage


class SQLiteCommandBus:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def publish(self, topic: str, payload_json: str) -> int:
        with connect_sqlite(str(self.db_path)) as conn:
            def _insert(c):
                return c.execute(
                    """
                    INSERT INTO queue_messages(topic, payload_json, status, claim_token, claimed_at, attempts)
                    VALUES (?, ?, 'pending', NULL, NULL, 0)
                    """,
                    (topic, payload_json),
                )

            cursor = execute_write_with_retry(conn, _insert)
            conn.commit()
            return int(cursor.lastrowid)

    def consume_pending(self, limit: int, inflight_timeout_seconds: int = 30) -> list[BusMessage]:
        claim_token = str(uuid.uuid4())
        with connect_sqlite(str(self.db_path)) as conn:
            stale_before = (datetime.now(UTC) - timedelta(seconds=inflight_timeout_seconds)).isoformat()
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE queue_messages
                    SET status = 'pending', claim_token = NULL, claimed_at = NULL
                    WHERE status = 'inflight' AND claimed_at IS NOT NULL AND claimed_at < ?
                    """,
                    (stale_before,),
                ),
            )
            pending_ids = [
                int(row["id"])
                for row in conn.execute(
                    """
                    SELECT id FROM queue_messages
                    WHERE status = 'pending'
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            ]
            if not pending_ids:
                conn.commit()
                return []

            placeholders = ", ".join("?" for _ in pending_ids)
            claimed_at = datetime.now(UTC).isoformat()
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    f"""
                    UPDATE queue_messages
                    SET status = 'inflight', claim_token = ?, claimed_at = ?, attempts = attempts + 1
                    WHERE status = 'pending' AND id IN ({placeholders})
                    """,
                    (claim_token, claimed_at, *pending_ids),
                ),
            )
            rows = conn.execute(
                """
                SELECT id, topic, payload_json FROM queue_messages
                WHERE status = 'inflight' AND claim_token = ?
                ORDER BY id ASC
                """,
                (claim_token,),
            ).fetchall()
            conn.commit()
            return [
                BusMessage(
                    id=int(row["id"]),
                    topic=str(row["topic"]),
                    payload_json=str(row["payload_json"]),
                    claim_token=claim_token,
                )
                for row in rows
            ]

    def ack(self, message_id: int, claim_token: str) -> None:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE queue_messages
                    SET status = 'acked', claim_token = NULL, claimed_at = NULL
                    WHERE id = ? AND claim_token = ? AND status = 'inflight'
                    """,
                    (message_id, claim_token),
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("Cannot ack message without current claim ownership.")
            conn.commit()
