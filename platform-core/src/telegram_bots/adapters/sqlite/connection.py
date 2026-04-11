from __future__ import annotations

import random
import sqlite3
from time import sleep
from typing import Callable, TypeVar

T = TypeVar("T")


def connect_sqlite(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def execute_write_with_retry(
    conn: sqlite3.Connection, operation: Callable[[sqlite3.Connection], T], max_retries: int = 3
) -> T:
    attempts = 0
    while True:
        savepoint_name = f"retry_attempt_{attempts}"
        conn.execute(f"SAVEPOINT {savepoint_name}")
        try:
            result = operation(conn)
            conn.execute(f"RELEASE SAVEPOINT {savepoint_name}")
            return result
        except sqlite3.OperationalError as exc:
            conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint_name}")
            conn.execute(f"RELEASE SAVEPOINT {savepoint_name}")
            attempts += 1
            if "locked" not in str(exc).lower() or attempts > max_retries:
                raise
            sleep(random.uniform(0.01, 0.05))
