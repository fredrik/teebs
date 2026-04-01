"""Shared test fixtures."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from teebs.db import Database

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def db(tmp_path: Path) -> Database:
    """Create a fresh in-memory-like database for each test."""
    db = Database(tmp_path / "test.db")
    db.create_tables()
    return db
