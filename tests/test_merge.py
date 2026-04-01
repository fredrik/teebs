"""Tests for the merge engine."""

from __future__ import annotations

from typing import TYPE_CHECKING

from teebs.db.orm import Album, Track
from teebs.merge import merge_entity, write_source_values

if TYPE_CHECKING:
    from teebs.db import Database


def test_merge_album_scalar_fields(db: Database):
    with db.session() as session:
        album = Album(title="Old Title")
        session.add(album)
        session.flush()

        write_source_values(
            session,
            "file_tags",
            "album",
            album.id,
            {"title": "OK Computer", "year": "1997", "country": "UK"},
            priority=10,
        )
        session.flush()

        merge_entity(session, "album", album.id)
        session.flush()

        assert album.title == "OK Computer"
        assert album.year == 1997  # noqa: PLR2004
        assert album.country == "UK"
        session.commit()


def test_merge_priority_resolution(db: Database):
    """Higher priority source wins."""
    with db.session() as session:
        album = Album(title="")
        session.add(album)
        session.flush()

        write_source_values(
            session,
            "file_tags",
            "album",
            album.id,
            {"title": "file title", "year": "2003"},
            priority=10,
        )
        write_source_values(
            session,
            "musicbrainz",
            "album",
            album.id,
            {"title": "MB title", "year": "1997"},
            priority=50,
        )
        session.flush()

        merge_entity(session, "album", album.id)
        session.flush()

        assert album.title == "MB title"
        assert album.year == 1997  # noqa: PLR2004
        session.commit()


def test_merge_user_overrides(db: Database):
    """User source (highest priority) overrides everything."""
    with db.session() as session:
        album = Album(title="")
        session.add(album)
        session.flush()

        write_source_values(
            session, "musicbrainz", "album", album.id, {"year": "1997"}, priority=50
        )
        write_source_values(
            session, "user", "album", album.id, {"year": "2000"}, priority=100
        )
        session.flush()

        merge_entity(session, "album", album.id)
        session.flush()

        assert album.year == 2000  # noqa: PLR2004
        session.commit()


def test_merge_album_genres(db: Database):
    with db.session() as session:
        album = Album(title="Test")
        session.add(album)
        session.flush()

        write_source_values(
            session,
            "file_tags",
            "album",
            album.id,
            {"genres": "Rock, Alternative"},
            priority=10,
        )
        session.flush()

        merge_entity(session, "album", album.id)
        session.flush()

        info = album.to_info()
        assert "Rock" in info.genres
        assert "Alternative" in info.genres
        session.commit()


def test_merge_album_artist(db: Database):
    with db.session() as session:
        album = Album(title="Test")
        session.add(album)
        session.flush()

        write_source_values(
            session,
            "musicbrainz",
            "album",
            album.id,
            {"artist": "Radiohead"},
            priority=50,
        )
        session.flush()

        merge_entity(session, "album", album.id)
        session.flush()

        info = album.to_info()
        assert len(info.artists) == 1
        assert info.artists[0].name == "Radiohead"
        session.commit()


def test_merge_track(db: Database):
    with db.session() as session:
        album = Album(title="Test")
        session.add(album)
        session.flush()

        track = Track(path="/test.flac", album_id=album.id, title="Old")
        session.add(track)
        session.flush()

        write_source_values(
            session,
            "file_tags",
            "track",
            track.id,
            {"title": "Karma Police", "track": "5", "length": "262.0"},
            priority=10,
        )
        session.flush()

        merge_entity(session, "track", track.id)
        session.flush()

        assert track.title == "Karma Police"
        assert track.track == 5  # noqa: PLR2004
        assert track.length == 262.0  # noqa: PLR2004
        session.commit()
