"""Merge engine — compute merged view from source values.

Applies configurable merge rules to resolve per-field values from
multiple sources into the merged view tables.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from sqlalchemy import select

from teebs.db.orm import (
    Album,
    AlbumGenre,
    Artist,
    ArtistCredit,
    Genre,
    Source,
    SourceValue,
    Track,
    TrackGenre,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


# Fields that map to scalar columns on albums/tracks.
_ALBUM_SCALAR_FIELDS = frozenset(
    {
        "title",
        "year",
        "month",
        "day",
        "original_year",
        "original_month",
        "original_day",
        "country",
        "label",
        "catalognum",
        "albumstatus",
        "albumdisambig",
        "media",
        "script",
        "language",
        "barcode",
    }
)

_TRACK_SCALAR_FIELDS = frozenset(
    {
        "title",
        "track",
        "disc",
        "disctitle",
        "lyrics",
        "comments",
        "bpm",
        "initial_key",
        "length",
    }
)

_INT_FIELDS = frozenset(
    {
        "year",
        "month",
        "day",
        "original_year",
        "original_month",
        "original_day",
        "track",
        "disc",
        "bpm",
    }
)

_FLOAT_FIELDS = frozenset({"length"})


def _convert_value(field: str, value: str) -> str | int | float | None:
    """Convert a source_value text value to the appropriate Python type."""
    if not value:
        return None
    if field in _INT_FIELDS:
        try:
            return int(value)
        except ValueError:
            return None
    if field in _FLOAT_FIELDS:
        try:
            return float(value)
        except ValueError:
            return None
    return value


def get_or_create_source(session: Session, name: str, priority: int = 0) -> Source:
    """Get an existing source by name, or create it."""
    source = session.execute(select(Source).where(Source.name == name)).scalar_one_or_none()
    if source is None:
        source = Source(name=name, priority=priority, enabled=True)
        session.add(source)
        session.flush()
    return source


def write_source_values(  # noqa: PLR0913
    session: Session,
    source_name: str,
    entity_type: str,
    entity_id: int,
    fields: dict[str, str],
    *,
    confidence: float = 1.0,
    priority: int = 0,
) -> None:
    """Write per-field source values for an entity."""
    source = get_or_create_source(session, source_name, priority)
    now = time.time()
    for field, value in fields.items():
        existing = session.execute(
            select(SourceValue).where(
                SourceValue.source_id == source.id,
                SourceValue.entity_type == entity_type,
                SourceValue.entity_id == entity_id,
                SourceValue.field == field,
            )
        ).scalar_one_or_none()
        if existing:
            existing.value = value
            existing.confidence = confidence
            existing.fetched_at = now
        else:
            session.add(
                SourceValue(
                    source_id=source.id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    field=field,
                    value=value,
                    confidence=confidence,
                    fetched_at=now,
                )
            )


def merge_entity(
    session: Session,
    entity_type: str,
    entity_id: int,
) -> None:
    """Recompute merged view for a single entity from source values.

    Strategy: highest-priority source with a non-empty value wins (per field).
    For genres: union from all sources.
    For artists: highest-priority source wins entirely.
    """
    # Load all source values for this entity, ordered by source priority desc.
    rows = session.execute(
        select(SourceValue, Source.priority, Source.name)
        .join(Source, SourceValue.source_id == Source.id)
        .where(
            SourceValue.entity_type == entity_type,
            SourceValue.entity_id == entity_id,
        )
        .order_by(Source.priority.desc())
    ).all()

    if not rows:
        return

    # Group by field, pick highest priority non-empty value.
    resolved: dict[str, str] = {}
    for sv, _priority, _source_name in rows:
        if sv.field not in resolved and sv.value:
            resolved[sv.field] = sv.value

    if entity_type == "album":
        _merge_album(session, entity_id, resolved)
    elif entity_type == "track":
        _merge_track(session, entity_id, resolved)


def _merge_album(session: Session, album_id: int, resolved: dict[str, str]) -> None:
    """Apply resolved values to an album row."""
    album = session.get(Album, album_id)
    if album is None:
        return

    for field, value in resolved.items():
        if field in _ALBUM_SCALAR_FIELDS:
            converted = _convert_value(field, value)
            if converted is not None or field not in _INT_FIELDS | _FLOAT_FIELDS:
                setattr(album, field, converted)

    # Handle genres (union strategy).
    if "genres" in resolved:
        genre_names = [g.strip() for g in resolved["genres"].split(",") if g.strip()]
        _sync_album_genres(session, album_id, genre_names)

    # Handle artists (highest priority source wins entirely).
    if "artist" in resolved:
        _sync_album_artist(session, album_id, resolved["artist"])


def _merge_track(session: Session, track_id: int, resolved: dict[str, str]) -> None:
    """Apply resolved values to a track row."""
    track = session.get(Track, track_id)
    if track is None:
        return

    for field, value in resolved.items():
        if field in _TRACK_SCALAR_FIELDS:
            converted = _convert_value(field, value)
            if converted is not None or field not in _INT_FIELDS | _FLOAT_FIELDS:
                setattr(track, field, converted)

    # Handle genres.
    if "genres" in resolved:
        genre_names = [g.strip() for g in resolved["genres"].split(",") if g.strip()]
        _sync_track_genres(session, track_id, genre_names)

    # Handle artists.
    if "artist" in resolved:
        _sync_track_artist(session, track_id, resolved["artist"])


def _get_or_create_genre(session: Session, name: str) -> Genre:
    genre = session.execute(select(Genre).where(Genre.name == name)).scalar_one_or_none()
    if genre is None:
        genre = Genre(name=name)
        session.add(genre)
        session.flush()
    return genre


def _get_or_create_artist(session: Session, name: str) -> Artist:
    artist = session.execute(select(Artist).where(Artist.name == name)).scalar_one_or_none()
    if artist is None:
        artist = Artist(name=name, sort_name=name)
        session.add(artist)
        session.flush()
    return artist


def _sync_album_genres(session: Session, album_id: int, genre_names: list[str]) -> None:
    """Replace album genres with the given list."""
    # Remove existing.
    existing = (
        session.execute(select(AlbumGenre).where(AlbumGenre.album_id == album_id)).scalars().all()
    )
    for ag in existing:
        session.delete(ag)
    session.flush()

    # Add new.
    for name in genre_names:
        genre = _get_or_create_genre(session, name)
        session.add(AlbumGenre(album_id=album_id, genre_id=genre.id))


def _sync_track_genres(session: Session, track_id: int, genre_names: list[str]) -> None:
    """Replace track genres with the given list."""
    existing = (
        session.execute(select(TrackGenre).where(TrackGenre.track_id == track_id)).scalars().all()
    )
    for tg in existing:
        session.delete(tg)
    session.flush()

    for name in genre_names:
        genre = _get_or_create_genre(session, name)
        session.add(TrackGenre(track_id=track_id, genre_id=genre.id))


def _sync_album_artist(session: Session, album_id: int, artist_name: str) -> None:
    """Set the album's primary artist credit."""
    # Remove existing album credits.
    existing = (
        session.execute(select(ArtistCredit).where(ArtistCredit.album_id == album_id))
        .scalars()
        .all()
    )
    for ac in existing:
        session.delete(ac)
    session.flush()

    artist = _get_or_create_artist(session, artist_name)
    session.add(
        ArtistCredit(
            artist_id=artist.id,
            album_id=album_id,
            role="artist",
            position=0,
        )
    )


def _sync_track_artist(session: Session, track_id: int, artist_name: str) -> None:
    """Set the track's primary artist credit."""
    existing = (
        session.execute(select(ArtistCredit).where(ArtistCredit.track_id == track_id))
        .scalars()
        .all()
    )
    for ac in existing:
        session.delete(ac)
    session.flush()

    artist = _get_or_create_artist(session, artist_name)
    session.add(
        ArtistCredit(
            artist_id=artist.id,
            track_id=track_id,
            role="artist",
            position=0,
        )
    )
