from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import telegram_bots.adapters.sqlite.migrations as migrations_module
from telegram_bots.adapters.sqlite.migrations import MIGRATIONS, Migration, MigrationRunner


@pytest.mark.integration
@pytest.mark.sqlite
def test_migrations_apply_clean_db(sqlite_test_db_path: Path) -> None:
    runner = MigrationRunner(sqlite_test_db_path)

    runner.apply()

    with sqlite3.connect(sqlite_test_db_path) as conn:
        table_names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    assert "schema_migrations" in table_names
    assert versions == {migration.version for migration in MIGRATIONS}


@pytest.mark.integration
@pytest.mark.sqlite
def test_migrations_configure_sqlite_pragmas(sqlite_test_db_path: Path) -> None:
    runner = MigrationRunner(sqlite_test_db_path)

    runner.apply()

    with sqlite3.connect(sqlite_test_db_path) as conn:
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        MigrationRunner._configure_connection(conn)
        foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        busy_timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]

    assert journal_mode.lower() == "wal"
    assert foreign_keys == 1
    assert busy_timeout == 5000


@pytest.mark.integration
@pytest.mark.sqlite
def test_migrations_idempotent(sqlite_test_db_path: Path) -> None:
    runner = MigrationRunner(sqlite_test_db_path)

    runner.apply()
    with sqlite3.connect(sqlite_test_db_path) as conn:
        first_pass_versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    runner.apply()

    with sqlite3.connect(sqlite_test_db_path) as conn:
        second_pass_versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    assert first_pass_versions == second_pass_versions
    assert second_pass_versions == {migration.version for migration in MIGRATIONS}


@pytest.mark.integration
@pytest.mark.sqlite
def test_sqlite_test_db_fixture_uses_test_specific_name(
    sqlite_test_db_path: Path, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    assert sqlite_test_db_path.parent == tmp_path
    assert sqlite_test_db_path.name == f"{request.node.name}.sqlite3"


@pytest.mark.integration
@pytest.mark.sqlite
def test_migration_apply_is_atomic_per_version(
    sqlite_test_db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_migration = Migration(
        version="9999_failing_migration",
        sql="""
        CREATE TABLE should_not_exist (id INTEGER PRIMARY KEY);
        SELECT not_a_function();
        """,
    )
    monkeypatch.setattr(migrations_module, "MIGRATIONS", (*MIGRATIONS, bad_migration))

    runner = MigrationRunner(sqlite_test_db_path)
    with pytest.raises(sqlite3.Error):
        runner.apply()

    with sqlite3.connect(sqlite_test_db_path) as conn:
        table_names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    assert "should_not_exist" not in table_names
    assert "9999_failing_migration" not in versions


@pytest.mark.integration
@pytest.mark.sqlite
def test_upgrade_from_phase1_schema_applies_new_migration(sqlite_test_db_path: Path) -> None:
    with sqlite3.connect(sqlite_test_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute("INSERT INTO schema_migrations(version) VALUES ('0001_init_schema_migrations');")
        conn.execute("INSERT INTO schema_migrations(version) VALUES ('0002_init_platform_core_schema');")
        conn.commit()

    runner = MigrationRunner(sqlite_test_db_path)
    runner.apply()

    with sqlite3.connect(sqlite_test_db_path) as conn:
        table_names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    assert "global_grants" in table_names
    assert "0003_add_global_grants" in versions
