from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Migration:
    version: str
    sql: str


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001_init_schema_migrations",
        sql="""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """,
    ),
    Migration(
        version="0002_init_platform_core_schema",
        sql="""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_user_id INTEGER NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS group_memberships (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            PRIMARY KEY (user_id, group_id)
        );

        CREATE TABLE IF NOT EXISTS permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope TEXT NOT NULL,
            name TEXT NOT NULL,
            UNIQUE(scope, name)
        );

        CREATE TABLE IF NOT EXISTS role_permissions (
            role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
            permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
            PRIMARY KEY (role_id, permission_id)
        );

        CREATE TABLE IF NOT EXISTS apps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bot_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bot_key TEXT NOT NULL UNIQUE,
            bot_type TEXT NOT NULL,
            telegram_username TEXT NOT NULL,
            app_id INTEGER REFERENCES apps(id) ON DELETE SET NULL,
            governance_scope TEXT NULL,
            enabled INTEGER NOT NULL,
            token_ref TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS app_grants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            principal_type TEXT NOT NULL,
            principal_id INTEGER NOT NULL,
            app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
            role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
            CHECK (principal_type IN ('user', 'group')),
            UNIQUE(principal_type, principal_id, app_id, role_id)
        );

        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            key TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            status TEXT NOT NULL,
            last_heartbeat_at TEXT NULL,
            metadata_json TEXT NULL
        );

        CREATE TABLE IF NOT EXISTS commands (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT NOT NULL UNIQUE,
            app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
            requested_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_id TEXT NULL REFERENCES devices(id) ON DELETE SET NULL,
            operation TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            state TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS command_origins (
            command_id TEXT PRIMARY KEY REFERENCES commands(id) ON DELETE CASCADE,
            bot_key TEXT NOT NULL REFERENCES bot_registrations(bot_key) ON DELETE RESTRICT,
            chat_id INTEGER NOT NULL,
            message_id INTEGER NOT NULL,
            reply_to_message_id INTEGER NULL
        );

        CREATE TABLE IF NOT EXISTS command_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            command_id TEXT NOT NULL REFERENCES commands(id) ON DELETE CASCADE,
            attempt_no INTEGER NOT NULL,
            leased_by_device_id TEXT NULL REFERENCES devices(id) ON DELETE SET NULL,
            lease_token TEXT NULL,
            started_at TEXT NOT NULL,
            heartbeat_at TEXT NULL,
            finished_at TEXT NULL,
            error_json TEXT NULL,
            UNIQUE(command_id, attempt_no)
        );

        CREATE TABLE IF NOT EXISTS command_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            command_id TEXT NOT NULL REFERENCES commands(id) ON DELETE CASCADE,
            type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS codex_sessions (
            id TEXT PRIMARY KEY,
            app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            chat_id INTEGER NOT NULL,
            device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE RESTRICT,
            external_session_id TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            closed_at TEXT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_user_id INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
            action TEXT NOT NULL,
            reason TEXT NULL,
            target_type TEXT NULL,
            target_id TEXT NULL,
            redacted_payload_json TEXT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS queue_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL,
            claim_token TEXT NULL,
            claimed_at TEXT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """,
    ),
    Migration(
        version="0003_add_global_grants",
        sql="""
        CREATE TABLE IF NOT EXISTS global_grants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            principal_type TEXT NOT NULL,
            principal_id INTEGER NOT NULL,
            role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
            CHECK (principal_type IN ('user', 'group')),
            UNIQUE(principal_type, principal_id, role_id)
        );
        """,
    ),
)


class MigrationRunner:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def apply(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            self._configure_connection(conn)
            self._ensure_schema_migrations_table(conn)

            applied_versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
            for migration in MIGRATIONS:
                if migration.version in applied_versions:
                    continue
                script = (
                    "BEGIN IMMEDIATE;\n"
                    f"{migration.sql}\n"
                    f"INSERT INTO schema_migrations(version) VALUES ('{migration.version}');\n"
                    "COMMIT;\n"
                )
                try:
                    conn.executescript(script)
                except sqlite3.Error:
                    conn.execute("ROLLBACK;")
                    raise
            conn.commit()

    @staticmethod
    def _configure_connection(conn: sqlite3.Connection) -> None:
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")

    @staticmethod
    def _ensure_schema_migrations_table(conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
