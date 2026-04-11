from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sqlite_test_db_path(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    return tmp_path / f"{request.node.name}.sqlite3"
