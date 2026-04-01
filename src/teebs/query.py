"""Query parsing and execution against the merged view."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from teebs.db.orm import Album, AlbumGenre, Artist, ArtistCredit, Genre, Track, TrackGenre

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from sqlalchemy.sql import Select


def _parse_query(query_str: str) -> list[tuple[str, str]]:
    """Parse 'field:value field:value' or bare text into (field, value) pairs.

    Bare text (no colon) matches against title fields.
    """
    terms: list[tuple[str, str]] = []
    for token in _tokenize(query_str):
        if ":" in token:
            field, _, value = token.partition(":")
            terms.append((field.strip().lower(), value.strip()))
        else:
            terms.append(("title", token.strip()))
    return terms


def _tokenize(query_str: str) -> list[str]:
    """Split query string respecting quoted values."""
    tokens: list[str] = []
    for match in re.finditer(r'(\w+:"[^"]*"|\w+:\S+|\S+)', query_str):
        token = match.group(1)
        # Strip surrounding quotes from value part.
        if ":" in token:
            field, _, value = token.partition(":")
            value = value.strip('"')
            token = f"{field}:{value}"
        else:
            token = token.strip('"')
        tokens.append(token)
    return tokens


def query_albums(session: Session, query_str: str | None = None) -> list[Album]:
    """Query albums, optionally filtering by field:value terms."""
    stmt: Select = select(Album).options(
        joinedload(Album.tracks),
        joinedload(Album.artist_credits).joinedload(ArtistCredit.artist),
        joinedload(Album.genres).joinedload(AlbumGenre.genre),
    )

    if query_str:
        terms = _parse_query(query_str)
        for field, value in terms:
            stmt = _apply_album_filter(stmt, field, value)

    return list(session.execute(stmt).unique().scalars().all())


def _apply_album_filter(stmt: Select, field: str, value: str) -> Select:  # noqa: PLR0911
    """Apply a single field:value filter to an album query."""
    if field == "title":
        return stmt.where(Album.title.ilike(f"%{value}%"))
    if field == "year":
        return stmt.where(Album.year == int(value))
    if field == "country":
        return stmt.where(Album.country.ilike(f"%{value}%"))
    if field == "label":
        return stmt.where(Album.label.ilike(f"%{value}%"))
    if field == "catalognum":
        return stmt.where(Album.catalognum.ilike(f"%{value}%"))
    if field == "media":
        return stmt.where(Album.media.ilike(f"%{value}%"))
    if field == "barcode":
        return stmt.where(Album.barcode.ilike(f"%{value}%"))
    if field == "artist":
        return stmt.where(
            Album.artist_credits.any(ArtistCredit.artist.has(Artist.name.ilike(f"%{value}%")))
        )
    if field == "genre":
        return stmt.where(Album.genres.any(AlbumGenre.genre.has(Genre.name.ilike(f"%{value}%"))))
    if field == "format":
        return stmt.where(Album.tracks.any(Track.format.ilike(f"%{value}%")))
    # Unknown field — ignore silently.
    return stmt


def query_tracks(session: Session, query_str: str | None = None) -> list[Track]:
    """Query tracks, optionally filtering by field:value terms."""
    stmt: Select = select(Track).options(
        joinedload(Track.album),
        joinedload(Track.artist_credits).joinedload(ArtistCredit.artist),
        joinedload(Track.genres).joinedload(TrackGenre.genre),
    )

    if query_str:
        terms = _parse_query(query_str)
        for field, value in terms:
            stmt = _apply_track_filter(stmt, field, value)

    return list(session.execute(stmt).unique().scalars().all())


def _apply_track_filter(stmt: Select, field: str, value: str) -> Select:  # noqa: PLR0911
    """Apply a single field:value filter to a track query."""
    if field == "title":
        return stmt.where(Track.title.ilike(f"%{value}%"))
    if field == "album":
        return stmt.where(Track.album.has(Album.title.ilike(f"%{value}%")))
    if field == "year":
        return stmt.where(Track.album.has(Album.year == int(value)))
    if field == "artist":
        return stmt.where(
            or_(
                Track.artist_credits.any(ArtistCredit.artist.has(Artist.name.ilike(f"%{value}%"))),
                Track.album.has(
                    Album.artist_credits.any(
                        ArtistCredit.artist.has(Artist.name.ilike(f"%{value}%"))
                    )
                ),
            )
        )
    if field == "genre":
        return stmt.where(Track.genres.any(TrackGenre.genre.has(Genre.name.ilike(f"%{value}%"))))
    if field == "format":
        return stmt.where(Track.format.ilike(f"%{value}%"))
    if field == "path":
        return stmt.where(Track.path.ilike(f"%{value}%"))
    return stmt


def get_album_by_id(session: Session, album_id: int) -> Album | None:
    """Get a single album with all relationships loaded."""
    stmt = (
        select(Album)
        .options(
            joinedload(Album.tracks)
            .joinedload(Track.artist_credits)
            .joinedload(ArtistCredit.artist),
            joinedload(Album.tracks).joinedload(Track.genres).joinedload(TrackGenre.genre),
            joinedload(Album.artist_credits).joinedload(ArtistCredit.artist),
            joinedload(Album.genres).joinedload(AlbumGenre.genre),
            joinedload(Album.external_ids),
        )
        .where(Album.id == album_id)
    )
    return session.execute(stmt).unique().scalars().first()


def get_track_by_id(session: Session, track_id: int) -> Track | None:
    """Get a single track with all relationships loaded."""
    stmt = (
        select(Track)
        .options(
            joinedload(Track.album),
            joinedload(Track.artist_credits).joinedload(ArtistCredit.artist),
            joinedload(Track.genres).joinedload(TrackGenre.genre),
            joinedload(Track.external_ids),
        )
        .where(Track.id == track_id)
    )
    return session.execute(stmt).unique().scalars().first()
