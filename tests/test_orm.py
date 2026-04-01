"""Tests for ORM models — round-trip to_info / update_from."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy.exc import IntegrityError

from teebs.db.orm import Album, AlbumGenre, Artist, ArtistCredit, Genre, Track, TrackGenre
from teebs.models import AlbumInfo

if TYPE_CHECKING:
    from teebs.db import Database


def test_album_round_trip(db: Database):
    with db.session() as session:
        album = Album(title="OK Computer", year=1997, country="UK")
        session.add(album)
        session.flush()

        info = album.to_info()
        assert info.title == "OK Computer"
        assert info.year == 1997  # noqa: PLR2004
        assert info.country == "UK"

        # Update from a modified info.
        info2 = AlbumInfo(title="Kid A", year=2000)
        album.update_from(info2)
        assert album.title == "Kid A"
        assert album.year == 2000  # noqa: PLR2004

        session.commit()


def test_track_round_trip(db: Database):
    with db.session() as session:
        album = Album(title="OK Computer")
        session.add(album)
        session.flush()

        track = Track(path="/music/01.flac", album_id=album.id, title="Airbag", track=1)
        session.add(track)
        session.flush()

        info = track.to_info()
        assert info.title == "Airbag"
        assert info.track == 1
        assert info.album == "OK Computer"

        session.commit()


def test_artist_credits(db: Database):
    with db.session() as session:
        artist = Artist(name="Radiohead", sort_name="Radiohead")
        session.add(artist)
        session.flush()

        album = Album(title="OK Computer")
        session.add(album)
        session.flush()

        credit = ArtistCredit(
            artist_id=artist.id,
            album_id=album.id,
            role="artist",
            position=0,
        )
        session.add(credit)
        session.flush()

        ref = credit.to_artist_ref()
        assert ref.name == "Radiohead"
        assert ref.role == "artist"

        info = album.to_info()
        assert len(info.artists) == 1
        assert info.artists[0].name == "Radiohead"

        session.commit()


def test_genres(db: Database):
    with db.session() as session:
        genre = Genre(name="Alternative Rock")
        session.add(genre)
        session.flush()

        album = Album(title="OK Computer")
        session.add(album)
        session.flush()

        session.add(AlbumGenre(album_id=album.id, genre_id=genre.id))
        session.flush()

        info = album.to_info()
        assert info.genres == ["Alternative Rock"]

        session.commit()


def test_track_genres(db: Database):
    with db.session() as session:
        genre = Genre(name="Electronic")
        session.add(genre)
        session.flush()

        track = Track(path="/music/01.flac", title="Fitter Happier")
        session.add(track)
        session.flush()

        session.add(TrackGenre(track_id=track.id, genre_id=genre.id))
        session.flush()

        info = track.to_info()
        assert info.genres == ["Electronic"]

        session.commit()


def test_foreign_keys_enforced(db: Database):
    """Verify SQLite foreign keys are on."""
    with db.session() as session:
        track = Track(path="/bad.flac", album_id=99999)
        session.add(track)
        with pytest.raises(IntegrityError):
            session.flush()
