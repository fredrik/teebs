"""Tests for the review workflow."""

from __future__ import annotations

from typing import TYPE_CHECKING

from teebs.db.orm import Album, PendingChange
from teebs.merge import get_or_create_source, write_source_values
from teebs.review import accept_all, accept_change, list_pending, reject_all, reject_change

if TYPE_CHECKING:
    from teebs.db import Database


def _create_pending(session, album_id: int) -> list[PendingChange]:
    """Create test pending changes."""
    source = get_or_create_source(session, "musicbrainz", priority=50)

    changes = [
        PendingChange(
            source_id=source.id,
            entity_type="album",
            entity_id=album_id,
            field="title",
            old_value="Old Title",
            new_value="OK Computer",
            confidence=0.95,
            status="pending",
        ),
        PendingChange(
            source_id=source.id,
            entity_type="album",
            entity_id=album_id,
            field="year",
            old_value="",
            new_value="1997",
            confidence=0.95,
            status="pending",
        ),
    ]
    session.add_all(changes)
    session.flush()
    return changes


def test_list_pending(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()
        _create_pending(session, album.id)
        session.commit()

        pending = list_pending(session)
        assert len(pending) == 2  # noqa: PLR2004


def test_accept_change(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()

        # Need source values for merge to work.
        write_source_values(
            session,
            "musicbrainz",
            "album",
            album.id,
            {"title": "OK Computer", "year": "1997"},
            priority=50,
        )

        changes = _create_pending(session, album.id)
        session.flush()

        accept_change(session, changes[0])
        session.flush()
        session.commit()

        assert changes[0].status == "accepted"
        assert changes[0].reviewed_by == "user"


def test_reject_change(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()
        changes = _create_pending(session, album.id)
        session.commit()

        reject_change(session, changes[0])
        assert changes[0].status == "rejected"


def test_accept_all(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()

        write_source_values(
            session,
            "musicbrainz",
            "album",
            album.id,
            {"title": "OK Computer", "year": "1997"},
            priority=50,
        )

        _create_pending(session, album.id)
        session.flush()

        count = accept_all(session)
        session.commit()

        assert count == 2  # noqa: PLR2004
        pending = list_pending(session)
        assert len(pending) == 0


def test_reject_all(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()
        _create_pending(session, album.id)
        session.commit()

        count = reject_all(session)
        assert count == 2  # noqa: PLR2004
        pending = list_pending(session)
        assert len(pending) == 0
