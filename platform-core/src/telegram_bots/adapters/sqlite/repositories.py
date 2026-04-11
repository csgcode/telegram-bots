from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path

from telegram_bots.adapters.sqlite.connection import connect_sqlite, execute_write_with_retry
from telegram_bots.core.entities import (
    App,
    BotRegistration,
    CodexSession,
    Command,
    CommandAttempt,
    Group,
    User,
)


class IdempotencyConflictError(ValueError):
    pass


class SQLiteIdentityRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_user(self, telegram_user_id: int, display_name: str, status: str = "active") -> User:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO users(telegram_user_id, display_name, status)
                    VALUES (?, ?, ?)
                    """,
                    (telegram_user_id, display_name, status),
                ),
            )
            conn.commit()
            return User(id=cursor.lastrowid, telegram_user_id=telegram_user_id, display_name=display_name, status=status)

    def create_group(self, name: str, status: str = "active") -> Group:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute("INSERT INTO groups(name, status) VALUES (?, ?)", (name, status)),
            )
            conn.commit()
            return Group(id=cursor.lastrowid, name=name, status=status)

    def add_user_to_group(self, user_id: int, group_id: int) -> None:
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    "INSERT OR IGNORE INTO group_memberships(user_id, group_id) VALUES (?, ?)",
                    (user_id, group_id),
                ),
            )
            conn.commit()

    def list_group_ids_for_user(self, user_id: int) -> list[int]:
        with connect_sqlite(str(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT group_id FROM group_memberships WHERE user_id = ? ORDER BY group_id ASC", (user_id,)
            ).fetchall()
            return [int(row["group_id"]) for row in rows]

    def get_user_by_telegram_id(self, telegram_user_id: int) -> User | None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute(
                "SELECT id, telegram_user_id, display_name, status FROM users WHERE telegram_user_id = ?",
                (telegram_user_id,),
            ).fetchone()
            if row is None:
                return None
            return User(
                id=int(row["id"]),
                telegram_user_id=int(row["telegram_user_id"]),
                display_name=str(row["display_name"]),
                status=str(row["status"]),
            )

    def create_app(self, key: str, name: str, status: str = "active") -> App:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    "INSERT INTO apps(key, name, status) VALUES (?, ?, ?)",
                    (key, name, status),
                ),
            )
            conn.commit()
            return App(id=cursor.lastrowid, key=key, name=name, status=status)

    def create_device(self, device_id: str, key: str, name: str, status: str = "active") -> str:
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO devices(id, key, name, status, last_heartbeat_at, metadata_json)
                    VALUES (?, ?, ?, ?, NULL, NULL)
                    """,
                    (device_id, key, name, status),
                ),
            )
            conn.commit()
            return device_id


class SQLiteBotRegistrationRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def register_bot(
        self,
        bot_key: str,
        bot_type: str,
        telegram_username: str,
        app_id: int | None,
        governance_scope: str | None,
        enabled: bool,
        token_ref: str,
    ) -> BotRegistration:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO bot_registrations(
                        bot_key, bot_type, telegram_username, app_id, governance_scope, enabled, token_ref
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (bot_key, bot_type, telegram_username, app_id, governance_scope, int(enabled), token_ref),
                ),
            )
            conn.commit()
            return BotRegistration(
                id=cursor.lastrowid,
                bot_key=bot_key,
                bot_type=bot_type,
                telegram_username=telegram_username,
                app_id=app_id,
                governance_scope=governance_scope,
                enabled=enabled,
                token_ref=token_ref,
            )

    def get_by_bot_key(self, bot_key: str) -> BotRegistration | None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute(
                """
                SELECT id, bot_key, bot_type, telegram_username, app_id, governance_scope, enabled, token_ref
                FROM bot_registrations WHERE bot_key = ?
                """,
                (bot_key,),
            ).fetchone()
            if row is None:
                return None
            return BotRegistration(
                id=int(row["id"]),
                bot_key=str(row["bot_key"]),
                bot_type=str(row["bot_type"]),
                telegram_username=str(row["telegram_username"]),
                app_id=int(row["app_id"]) if row["app_id"] is not None else None,
                governance_scope=str(row["governance_scope"]) if row["governance_scope"] is not None else None,
                enabled=bool(row["enabled"]),
                token_ref=str(row["token_ref"]),
            )


class SQLiteCommandRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_requested_command(
        self,
        idempotency_key: str,
        app_id: int,
        requested_by_user_id: int,
        operation: str,
        payload_json: str,
        origin_bot_key: str,
        origin_chat_id: int,
        origin_message_id: int,
        device_id: str | None = None,
    ) -> Command:
        command_id = str(uuid.uuid4())
        with connect_sqlite(str(self.db_path)) as conn:
            def _insert(c):
                c.execute(
                    """
                    INSERT INTO commands(
                        id, idempotency_key, app_id, requested_by_user_id, device_id, operation, payload_json, state
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'requested')
                    """,
                    (
                        command_id,
                        idempotency_key,
                        app_id,
                        requested_by_user_id,
                        device_id,
                        operation,
                        payload_json,
                    ),
                )
                c.execute(
                    """
                    INSERT INTO command_origins(command_id, bot_key, chat_id, message_id, reply_to_message_id)
                    VALUES (?, ?, ?, ?, NULL)
                    """,
                    (command_id, origin_bot_key, origin_chat_id, origin_message_id),
                )

            execute_write_with_retry(conn, _insert)
            conn.commit()
        return Command(
            id=command_id,
            idempotency_key=idempotency_key,
            app_id=app_id,
            requested_by_user_id=requested_by_user_id,
            device_id=device_id,
            operation=operation,
            payload_json=payload_json,
            state="requested",
            origin_bot_key=origin_bot_key,
            origin_chat_id=origin_chat_id,
            origin_message_id=origin_message_id,
        )

    def create_or_get_requested_command(
        self,
        idempotency_key: str,
        app_id: int,
        requested_by_user_id: int,
        operation: str,
        payload_json: str,
        origin_bot_key: str,
        origin_chat_id: int,
        origin_message_id: int,
        device_id: str | None = None,
    ) -> Command:
        try:
            return self.create_requested_command(
                idempotency_key=idempotency_key,
                app_id=app_id,
                requested_by_user_id=requested_by_user_id,
                operation=operation,
                payload_json=payload_json,
                origin_bot_key=origin_bot_key,
                origin_chat_id=origin_chat_id,
                origin_message_id=origin_message_id,
                device_id=device_id,
            )
        except sqlite3.IntegrityError as exc:
            if "commands.idempotency_key" not in str(exc):
                raise
            existing = self.get_by_idempotency_key(idempotency_key)
            if existing is None:
                raise
            if (
                existing.app_id != app_id
                or existing.requested_by_user_id != requested_by_user_id
                or existing.operation != operation
                or existing.payload_json != payload_json
                or existing.origin_bot_key != origin_bot_key
                or existing.origin_chat_id != origin_chat_id
                or existing.origin_message_id != origin_message_id
            ):
                raise IdempotencyConflictError("Idempotency key collision with non-equivalent command payload.")
            if device_id is not None and existing.device_id != device_id:
                raise IdempotencyConflictError("Idempotency key collision with non-equivalent command payload.")
            return existing

    def get_by_id(self, command_id: str) -> Command | None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute(
                """
                SELECT c.id, c.idempotency_key, c.app_id, c.requested_by_user_id, c.device_id, c.operation, c.payload_json,
                       c.state, o.bot_key, o.chat_id, o.message_id
                FROM commands c
                JOIN command_origins o ON o.command_id = c.id
                WHERE c.id = ?
                """,
                (command_id,),
            ).fetchone()
            if row is None:
                return None
            return Command(
                id=str(row["id"]),
                idempotency_key=str(row["idempotency_key"]),
                app_id=int(row["app_id"]),
                requested_by_user_id=int(row["requested_by_user_id"]),
                device_id=str(row["device_id"]) if row["device_id"] is not None else None,
                operation=str(row["operation"]),
                payload_json=str(row["payload_json"]),
                state=str(row["state"]),
                origin_bot_key=str(row["bot_key"]),
                origin_chat_id=int(row["chat_id"]),
                origin_message_id=int(row["message_id"]),
            )

    def get_by_idempotency_key(self, idempotency_key: str) -> Command | None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute(
                """
                SELECT c.id
                FROM commands c
                WHERE c.idempotency_key = ?
                """,
                (idempotency_key,),
            ).fetchone()
            if row is None:
                return None
            return self.get_by_id(str(row["id"]))

    def create_attempt(
        self,
        command_id: str,
        attempt_no: int,
        leased_by_device_id: str | None,
        lease_token: str | None,
        started_at: datetime,
    ) -> CommandAttempt:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO command_attempts(
                        command_id, attempt_no, leased_by_device_id, lease_token, started_at, finished_at, error_json
                    ) VALUES (?, ?, ?, ?, ?, NULL, NULL)
                    """,
                    (command_id, attempt_no, leased_by_device_id, lease_token, started_at.isoformat()),
                ),
            )
            conn.commit()
            return CommandAttempt(
                id=cursor.lastrowid,
                command_id=command_id,
                attempt_no=attempt_no,
                leased_by_device_id=leased_by_device_id,
                lease_token=lease_token,
                started_at=started_at,
                finished_at=None,
                error_json=None,
            )

    def list_attempts(self, command_id: str) -> list[CommandAttempt]:
        with connect_sqlite(str(self.db_path)) as conn:
            rows = conn.execute(
                """
                SELECT id, command_id, attempt_no, leased_by_device_id, lease_token, started_at, finished_at, error_json
                FROM command_attempts
                WHERE command_id = ?
                ORDER BY attempt_no ASC
                """,
                (command_id,),
            ).fetchall()
            return [
                CommandAttempt(
                    id=int(row["id"]),
                    command_id=str(row["command_id"]),
                    attempt_no=int(row["attempt_no"]),
                    leased_by_device_id=str(row["leased_by_device_id"]) if row["leased_by_device_id"] else None,
                    lease_token=str(row["lease_token"]) if row["lease_token"] else None,
                    started_at=datetime.fromisoformat(str(row["started_at"])),
                    finished_at=datetime.fromisoformat(str(row["finished_at"])) if row["finished_at"] else None,
                    error_json=str(row["error_json"]) if row["error_json"] else None,
                )
                for row in rows
            ]

    def transition_requested_to_accepted(self, command_id: str, device_id: str) -> bool:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE commands
                    SET state = 'accepted', device_id = COALESCE(device_id, ?)
                    WHERE id = ?
                      AND state = 'requested'
                      AND (device_id IS NULL OR device_id = ?)
                    """,
                    (device_id, command_id, device_id),
                ),
            )
            conn.commit()
            if cursor.rowcount == 1:
                return True

            row = conn.execute("SELECT state, device_id FROM commands WHERE id = ?", (command_id,)).fetchone()
            if row is None:
                return False
            return str(row["state"]) == "accepted" and str(row["device_id"]) == device_id

    def transition_accepted_to_running(
        self,
        command_id: str,
        device_id: str,
        lease_token: str,
        started_at: datetime | None = None,
    ) -> bool:
        started_at = started_at or datetime.now(UTC)
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE commands
                    SET state = 'running'
                    WHERE id = ? AND state = 'accepted' AND device_id = ?
                    """,
                    (command_id, device_id),
                ),
            )
            if cursor.rowcount != 1:
                replay_row = conn.execute(
                    "SELECT state, device_id FROM commands WHERE id = ?",
                    (command_id,),
                ).fetchone()
                if replay_row is not None and str(replay_row["state"]) == "running" and str(replay_row["device_id"]) == device_id:
                    existing = conn.execute(
                        """
                        SELECT 1
                        FROM command_attempts
                        WHERE command_id = ?
                          AND leased_by_device_id = ?
                          AND lease_token = ?
                          AND finished_at IS NULL
                        LIMIT 1
                        """,
                        (command_id, device_id, lease_token),
                    ).fetchone()
                    conn.commit()
                    return existing is not None
                conn.commit()
                return False

            current_attempt_no = conn.execute(
                "SELECT COALESCE(MAX(attempt_no), 0) FROM command_attempts WHERE command_id = ?",
                (command_id,),
            ).fetchone()[0]
            next_attempt_no = int(current_attempt_no) + 1
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO command_attempts(
                        command_id, attempt_no, leased_by_device_id, lease_token, started_at, finished_at, error_json
                    ) VALUES (?, ?, ?, ?, ?, NULL, NULL)
                    """,
                    (command_id, next_attempt_no, device_id, lease_token, started_at.isoformat()),
                ),
            )
            conn.commit()
            return True

    def expire_attempt_and_retry(
        self, command_id: str, attempt_no: int, expired_at: datetime | None = None
    ) -> int:
        expired_at = expired_at or datetime.now(UTC)
        with connect_sqlite(str(self.db_path)) as conn:
            updated = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE command_attempts
                    SET finished_at = ?, error_json = '{"reason":"lease_expired"}'
                    WHERE command_id = ? AND attempt_no = ? AND finished_at IS NULL
                    """,
                    (expired_at.isoformat(), command_id, attempt_no),
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("Attempt not found or already finished.")

            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    "UPDATE commands SET state = 'accepted' WHERE id = ? AND state = 'running'",
                    (command_id,),
                ),
            )
            conn.commit()
            return attempt_no + 1

    def transition_running_to_terminal(
        self,
        command_id: str,
        terminal_state: str,
        device_id: str,
        attempt_no: int,
        lease_token: str,
        finished_at: datetime | None = None,
    ) -> bool:
        if terminal_state not in {"succeeded", "failed", "cancelled", "expired"}:
            raise ValueError("Invalid terminal state.")
        finished_at = finished_at or datetime.now(UTC)
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    UPDATE commands
                    SET state = ?
                    WHERE id = ? AND state = 'running' AND device_id = ?
                      AND EXISTS (
                        SELECT 1
                        FROM command_attempts ca
                        WHERE ca.command_id = commands.id
                          AND ca.attempt_no = ?
                          AND ca.leased_by_device_id = ?
                          AND ca.lease_token = ?
                          AND ca.finished_at IS NULL
                      )
                    """,
                    (terminal_state, command_id, device_id, attempt_no, device_id, lease_token),
                ),
            )
            if cursor.rowcount == 1:
                execute_write_with_retry(
                    conn,
                    lambda c: c.execute(
                        """
                        UPDATE command_attempts
                        SET finished_at = ?
                        WHERE command_id = ? AND attempt_no = ? AND lease_token = ? AND finished_at IS NULL
                        """,
                        (finished_at.isoformat(), command_id, attempt_no, lease_token),
                    ),
                )
            conn.commit()
            return cursor.rowcount == 1


class SQLiteSessionRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_codex_session(
        self,
        app_id: int,
        user_id: int,
        chat_id: int,
        device_id: str,
        external_session_id: str,
        status: str,
    ) -> CodexSession:
        session_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO codex_sessions(
                        id, app_id, user_id, chat_id, device_id, external_session_id, status, created_at, updated_at, closed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        session_id,
                        app_id,
                        user_id,
                        chat_id,
                        device_id,
                        external_session_id,
                        status,
                        now.isoformat(),
                        now.isoformat(),
                    ),
                ),
            )
            conn.commit()
        return CodexSession(
            id=session_id,
            app_id=app_id,
            user_id=user_id,
            chat_id=chat_id,
            device_id=device_id,
            external_session_id=external_session_id,
            status=status,
            created_at=now,
            updated_at=now,
            closed_at=None,
        )

    def update_codex_session_status(self, session_id: str, status: str) -> None:
        now = datetime.now(UTC)
        closed_at = now.isoformat() if status == "closed" else None
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    "UPDATE codex_sessions SET status = ?, updated_at = ?, closed_at = ? WHERE id = ?",
                    (status, now.isoformat(), closed_at, session_id),
                ),
            )
            conn.commit()

    def get_codex_session(self, session_id: str) -> CodexSession | None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute(
                """
                SELECT id, app_id, user_id, chat_id, device_id, external_session_id, status, created_at, updated_at, closed_at
                FROM codex_sessions
                WHERE id = ?
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return CodexSession(
                id=str(row["id"]),
                app_id=int(row["app_id"]),
                user_id=int(row["user_id"]),
                chat_id=int(row["chat_id"]),
                device_id=str(row["device_id"]),
                external_session_id=str(row["external_session_id"]),
                status=str(row["status"]),
                created_at=datetime.fromisoformat(str(row["created_at"])),
                updated_at=datetime.fromisoformat(str(row["updated_at"])),
                closed_at=datetime.fromisoformat(str(row["closed_at"])) if row["closed_at"] else None,
            )
