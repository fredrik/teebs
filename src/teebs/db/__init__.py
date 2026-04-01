"""Database layer — engine, session, initialization."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from teebs.db.orm import Base

if TYPE_CHECKING:
    from pathlib import Path


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class Database:
    """Manages the SQLAlchemy engine and session lifecycle."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_engine(f"sqlite:///{path}")
        self._session_factory = sessionmaker(bind=self.engine)

    def create_tables(self) -> None:
        """Create all tables. For initial setup / tests."""
        Base.metadata.create_all(self.engine)

    def session(self) -> Session:
        """Create a new session."""
        return self._session_factory()
