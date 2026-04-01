"""Tests for query and formatting."""

from __future__ import annotations

from typing import TYPE_CHECKING

from teebs.db.orm import Album, AlbumGenre, Artist, ArtistCredit, Genre, Track, TrackGenre
from teebs.fmt import format_album_detail, format_album_line, format_duration, format_track_line
from teebs.query import get_album_by_id, get_track_by_id, query_albums, query_tracks

if TYPE_CHECKING:
    from teebs.db import Database


def _seed(session) -> tuple[Album, Album]:
    """Create two albums with tracks, artists, and genres."""
    artist1 = Artist(name="Radiohead", sort_name="Radiohead")
    artist2 = Artist(name="James Blake", sort_name="Blake, James")
    session.add_all([artist1, artist2])
    session.flush()

    genre_rock = Genre(name="Alternative Rock")
    genre_elec = Genre(name="Electronic")
    session.add_all([genre_rock, genre_elec])
    session.flush()

    album1 = Album(title="OK Computer", year=1997, country="UK")
    album2 = Album(title="Limit To Your Love", year=2010)
    session.add_all([album1, album2])
    session.flush()

    # Artist credits.
    session.add(ArtistCredit(artist_id=artist1.id, album_id=album1.id, position=0))
    session.add(ArtistCredit(artist_id=artist2.id, album_id=album2.id, position=0))

    # Genres.
    session.add(AlbumGenre(album_id=album1.id, genre_id=genre_rock.id))
    session.add(AlbumGenre(album_id=album2.id, genre_id=genre_elec.id))

    # Tracks.
    t1 = Track(path="/music/airbag.flac", album_id=album1.id, title="Airbag", track=1, length=284)
    t2 = Track(
        path="/music/paranoid.flac",
        album_id=album1.id,
        title="Paranoid Android",
        track=2,
        length=383,
    )
    t3 = Track(
        path="/music/limit.flac",
        album_id=album2.id,
        title="Limit To Your Love",
        track=1,
        length=274,
        format="FLAC",
        bitrate=1000000,
        samplerate=44100,
        bitdepth=16,
        channels=2,
    )
    session.add_all([t1, t2, t3])
    session.flush()

    session.add(ArtistCredit(artist_id=artist1.id, track_id=t1.id, position=0))
    session.add(ArtistCredit(artist_id=artist1.id, track_id=t2.id, position=0))
    session.add(ArtistCredit(artist_id=artist2.id, track_id=t3.id, position=0))
    session.add(TrackGenre(track_id=t3.id, genre_id=genre_elec.id))
    session.flush()

    return album1, album2


# --- Query tests ---


def test_query_all_albums(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_albums(session)
        assert len(results) == 2  # noqa: PLR2004


def test_query_albums_by_title(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_albums(session, "OK Computer")
        assert len(results) == 1
        assert results[0].title == "OK Computer"


def test_query_albums_by_artist(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_albums(session, "artist:blake")
        assert len(results) == 1
        assert results[0].title == "Limit To Your Love"


def test_query_albums_by_year(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_albums(session, "year:1997")
        assert len(results) == 1
        assert results[0].title == "OK Computer"


def test_query_albums_by_genre(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_albums(session, "genre:electronic")
        assert len(results) == 1
        assert results[0].title == "Limit To Your Love"


def test_query_tracks(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_tracks(session, "title:paranoid")
        assert len(results) == 1
        assert results[0].title == "Paranoid Android"


def test_query_tracks_by_artist(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        results = query_tracks(session, "artist:radiohead")
        assert len(results) == 2  # noqa: PLR2004


def test_get_album_by_id(db: Database):
    with db.session() as session:
        album1, _ = _seed(session)
        session.commit()

        result = get_album_by_id(session, album1.id)
        assert result is not None
        assert result.title == "OK Computer"
        assert len(result.tracks) == 2  # noqa: PLR2004


def test_get_track_by_id(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        tracks = query_tracks(session, "title:airbag")
        result = get_track_by_id(session, tracks[0].id)
        assert result is not None
        assert result.title == "Airbag"


def test_get_nonexistent(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        assert get_album_by_id(session, 9999) is None
        assert get_track_by_id(session, 9999) is None


# --- Formatting tests ---


def test_format_duration():
    assert format_duration(284.0) == "4:44"
    assert format_duration(60.0) == "1:00"
    assert format_duration(None) == "?:??"


def test_format_album_line(db: Database):
    with db.session() as session:
        album1, _ = _seed(session)
        session.commit()

        line = format_album_line(album1)
        assert "Radiohead" in line
        assert "OK Computer" in line
        assert "1997" in line
        assert "2 tracks" in line


def test_format_track_line(db: Database):
    with db.session() as session:
        _seed(session)
        session.commit()

        tracks = query_tracks(session, "title:airbag")
        line = format_track_line(tracks[0])
        assert "Airbag" in line
        assert "4:44" in line


def test_format_album_detail(db: Database):
    with db.session() as session:
        album1, _ = _seed(session)
        session.commit()

        result = get_album_by_id(session, album1.id)
        assert result is not None
        detail = format_album_detail(result)
        assert "Radiohead" in detail
        assert "OK Computer" in detail
        assert "Airbag" in detail
        assert "Paranoid Android" in detail
        assert "UK" in detail
