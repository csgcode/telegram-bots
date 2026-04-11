from __future__ import annotations

from pathlib import Path

from telegram_bots.adapters.sqlite.connection import connect_sqlite, execute_write_with_retry
from telegram_bots.core.entities import User


class SQLiteAuthorizationRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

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

    def get_effective_permissions(self, user_id: int, app_id: int | None) -> set[str]:
        if app_id is None:
            return self._get_global_permissions(user_id)
        return self._get_app_permissions(user_id, app_id)

    def append_audit_event(
        self,
        actor_user_id: int | None,
        action: str,
        reason: str,
        target_type: str | None = None,
        target_id: str | None = None,
        redacted_payload_json: str | None = None,
    ) -> None:
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO audit_events(
                        actor_user_id, action, reason, target_type, target_id, redacted_payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (actor_user_id, action, reason, target_type, target_id, redacted_payload_json),
                ),
            )
            conn.commit()

    def create_permission(self, key: str) -> int:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute("INSERT INTO permissions(key) VALUES (?)", (key,)),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def create_role(self, scope: str, name: str) -> int:
        with connect_sqlite(str(self.db_path)) as conn:
            cursor = execute_write_with_retry(
                conn,
                lambda c: c.execute("INSERT INTO roles(scope, name) VALUES (?, ?)", (scope, name)),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def add_permission_to_role(self, role_id: int, permission_id: int) -> None:
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    "INSERT OR IGNORE INTO role_permissions(role_id, permission_id) VALUES (?, ?)",
                    (role_id, permission_id),
                ),
            )
            conn.commit()

    def grant_app_role(self, principal_type: str, principal_id: int, app_id: int, role_id: int) -> None:
        self._ensure_role_scope(role_id=role_id, expected_scope="app")
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO app_grants(principal_type, principal_id, app_id, role_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (principal_type, principal_id, app_id, role_id),
                ),
            )
            conn.commit()

    def grant_global_role(self, principal_type: str, principal_id: int, role_id: int) -> None:
        self._ensure_role_scope(role_id=role_id, expected_scope="global")
        with connect_sqlite(str(self.db_path)) as conn:
            execute_write_with_retry(
                conn,
                lambda c: c.execute(
                    """
                    INSERT INTO global_grants(principal_type, principal_id, role_id)
                    VALUES (?, ?, ?)
                    """,
                    (principal_type, principal_id, role_id),
                ),
            )
            conn.commit()

    def _get_app_permissions(self, user_id: int, app_id: int) -> set[str]:
        query = """
            SELECT DISTINCT p.key AS permission_key
            FROM app_grants g
            JOIN roles r ON r.id = g.role_id AND r.scope = 'app'
            JOIN role_permissions rp ON rp.role_id = r.id
            JOIN permissions p ON p.id = rp.permission_id
            WHERE g.app_id = ?
              AND (
                (g.principal_type = 'user' AND g.principal_id = ?)
                OR
                (g.principal_type = 'group' AND g.principal_id IN (
                    SELECT gm.group_id
                    FROM group_memberships gm
                    JOIN groups gp ON gp.id = gm.group_id
                    WHERE gm.user_id = ? AND gp.status = 'active'
                ))
              )
        """
        with connect_sqlite(str(self.db_path)) as conn:
            rows = conn.execute(query, (app_id, user_id, user_id)).fetchall()
            return {str(row["permission_key"]) for row in rows}

    def _get_global_permissions(self, user_id: int) -> set[str]:
        query = """
            SELECT DISTINCT p.key AS permission_key
            FROM global_grants g
            JOIN roles r ON r.id = g.role_id AND r.scope = 'global'
            JOIN role_permissions rp ON rp.role_id = r.id
            JOIN permissions p ON p.id = rp.permission_id
            WHERE
              (g.principal_type = 'user' AND g.principal_id = ?)
              OR
              (g.principal_type = 'group' AND g.principal_id IN (
                    SELECT gm.group_id
                    FROM group_memberships gm
                    JOIN groups gp ON gp.id = gm.group_id
                    WHERE gm.user_id = ? AND gp.status = 'active'
              ))
        """
        with connect_sqlite(str(self.db_path)) as conn:
            rows = conn.execute(query, (user_id, user_id)).fetchall()
            return {str(row["permission_key"]) for row in rows}

    def _ensure_role_scope(self, role_id: int, expected_scope: str) -> None:
        with connect_sqlite(str(self.db_path)) as conn:
            row = conn.execute("SELECT scope FROM roles WHERE id = ?", (role_id,)).fetchone()
            if row is None:
                raise ValueError(f"Unknown role id: {role_id}")
            actual_scope = str(row["scope"])
            if actual_scope != expected_scope:
                raise ValueError(f"Role {role_id} has scope '{actual_scope}', expected '{expected_scope}'")
