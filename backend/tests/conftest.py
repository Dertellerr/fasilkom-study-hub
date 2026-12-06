"""Konfigurasi test: jangan pernah memakai database pengembangan."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TEST_DB = Path(tempfile.gettempdir()) / "stucil-tests.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["DATABASE_AUTO_CREATE"] = "true"


def pytest_sessionstart(session) -> None:
    _TEST_DB.unlink(missing_ok=True)


def pytest_sessionfinish(session, exitstatus) -> None:
    try:
        from backend.db import get_engine

        get_engine().dispose()
    except Exception:
        pass
    _TEST_DB.unlink(missing_ok=True)
