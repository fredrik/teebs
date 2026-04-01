"""Add music to the library — scan, copy, store in database."""

from __future__ import annotations

import shutil
import time
from typing import TYPE_CHECKING

from teebs.db.orm import Album, AlbumGenre, Artist, ArtistCredit, Genre, Track, TrackGenre
from teebs.models import display_artist
from teebs.scan import album_info_from_tracks, read_audio_properties, read_tags, scan_directory

if TYPE_CHECKING:
    from pathlib import Path

    from sqlalchemy.orm import Session

    from teebs.models import ArtistRef


def _get_or_create_artist(session: Session, ref: ArtistRef) -> Artist:
    """Find an existing artist by name, or create a new one."""
    artist = session.query(Artist).filter(Artist.name == ref.name).first()
    if artist is None:
        artist = Artist(
            name=ref.name,
            sort_name=ref.sort_name,
            mb_id=ref.mb_id or None,
        )
        session.add(artist)
        session.flush()
    return artist


def _get_or_create_genre(session: Session, name: str) -> Genre:
    """Find an existing genre by name, or create a new one."""
    genre = session.query(Genre).filter(Genre.name == name).first()
    if genre is None:
        genre = Genre(name=name)
        session.add(genre)
        session.flush()
    return genre


def _add_artist_credits(
    session: Session,
    artists: list[ArtistRef],
    *,
    album_id: int | None = None,
    track_id: int | None = None,
) -> None:
    """Create artist credit rows linking artists to an album or track."""
    for position, ref in enumerate(artists):
        artist = _get_or_create_artist(session, ref)
        credit = ArtistCredit(
            artist_id=artist.id,
            album_id=album_id,
            track_id=track_id,
            role=ref.role,
            credited_name=ref.credited_name,
            join_phrase=ref.join_phrase,
            position=position,
        )
        session.add(credit)


def add_directory(session: Session, source: Path, library_path: Path) -> list[Album]:
    """Scan a directory, copy files to library, create DB rows.

    Returns the list of Album ORM objects created.
    """
    grouped = scan_directory(source)
    albums: list[Album] = []

    for files in grouped.values():
        # Read tags for all tracks in this directory.
        track_infos = [read_tags(f) for f in files]
        album_info = album_info_from_tracks(track_infos)

        now = time.time()

        # Create album row.
        album = Album(added=now)
        album.update_from(album_info)
        session.add(album)
        session.flush()

        # Album artist credits.
        _add_artist_credits(session, album_info.artists, album_id=album.id)

        # Album genres.
        for genre_name in album_info.genres:
            genre = _get_or_create_genre(session, genre_name)
            session.add(AlbumGenre(album_id=album.id, genre_id=genre.id))

        # Determine destination directory inside the library.
        # Simple layout: library_path / AlbumArtist / AlbumTitle /

        artist_dir = display_artist(album_info.artists) or "Unknown Artist"
        album_dir = album_info.title or "Unknown Album"
        # Sanitize directory names.
        artist_dir = _sanitize_filename(artist_dir)
        album_dir = _sanitize_filename(album_dir)
        dest_dir = library_path / artist_dir / album_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        # Process each track.
        for file, track_info in zip(files, track_infos, strict=False):
            # Copy file to library.
            dest_file = dest_dir / file.name
            if not dest_file.exists():
                shutil.copy2(file, dest_file)

            # Read audio properties.
            audio_props = read_audio_properties(file)

            # Create track row.
            track = Track(
                path=str(dest_file),
                album_id=album.id,
                added=now,
                mtime=dest_file.stat().st_mtime,
                **audio_props,
            )
            track.update_from(track_info)
            session.add(track)
            session.flush()

            # Track artist credits.
            _add_artist_credits(session, track_info.artists, track_id=track.id)

            # Track genres.
            for genre_name in track_info.genres:
                genre = _get_or_create_genre(session, genre_name)
                session.add(TrackGenre(track_id=track.id, genre_id=genre.id))

        albums.append(album)

    return albums


def _sanitize_filename(name: str) -> str:
    """Remove or replace characters that are problematic in filenames."""
    replacements = {"/": "_", "\\": "_", ":": "_", "\0": ""}
    for char, replacement in replacements.items():
        name = name.replace(char, replacement)
    return name.strip(". ")
