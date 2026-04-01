"""Match workflow — wire up autotagger, MB client, source layer, and merge.

Orchestrates: query MB -> run autotagger -> write source values/matches
-> create pending changes or auto-accept -> merge.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from teebs.db.orm import Album, ArtistCredit, PendingChange, SourceMatch, Track
from teebs.matcher import tag_album
from teebs.matcher.match import Recommendation
from teebs.merge import get_or_create_source, merge_entity, write_source_values
from teebs.models import display_artist
from teebs.sources.musicbrainz import MusicBrainzSource

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from teebs.matcher.match import AlbumMatch

log = logging.getLogger(__name__)


def match_album(
    session: Session,
    album: Album,
    *,
    auto_accept_thresh: float = 0.04,
) -> AlbumMatch | None:
    """Run MusicBrainz matching for a single album.

    Returns the best AlbumMatch if one was found, or None.
    """
    # Build TrackInfo list from the album's tracks.
    tracks = (
        session.execute(
            select(Track)
            .where(Track.album_id == album.id)
            .options(
                joinedload(Track.artist_credits).joinedload(ArtistCredit.artist),
            )
        )
        .unique()
        .scalars()
        .all()
    )
    if not tracks:
        return None

    items = [t.to_info() for t in tracks]

    # Get artist and album title for MB search.
    info = album.to_info()
    artist_str = display_artist(info.artists)

    # Search MusicBrainz.
    mb = MusicBrainzSource()
    candidates = list(mb.search_albums(artist_str, info.title, va=info.comp))

    if not candidates:
        log.info("No MB candidates for %s - %s", artist_str, info.title)
        return None

    # Run autotagger.
    results = tag_album(items, candidates)
    if not results:
        return None

    best = results[0]
    log.info(
        "Best match for '%s - %s': '%s' (dist=%.3f, rec=%s)",
        artist_str,
        info.title,
        best.album.title,
        best.distance,
        best.recommendation.value,
    )

    # Write source values and matches.
    _store_match_results(session, album, list(tracks), best, auto_accept_thresh=auto_accept_thresh)

    return best


def _store_match_results(  # noqa: PLR0912, PLR0915
    session: Session,
    album: Album,
    tracks: list[Track],
    match: AlbumMatch,
    *,
    auto_accept_thresh: float,
) -> None:
    """Store match results in the source layer."""
    source = get_or_create_source(session, "musicbrainz", priority=50)
    now = time.time()
    cand = match.album
    confidence = 1.0 - match.distance

    # Album-level source values.
    album_fields: dict[str, str] = {}
    if cand.title:
        album_fields["title"] = cand.title
    if cand.year is not None:
        album_fields["year"] = str(cand.year)
    if cand.month is not None:
        album_fields["month"] = str(cand.month)
    if cand.day is not None:
        album_fields["day"] = str(cand.day)
    if cand.country:
        album_fields["country"] = cand.country
    if cand.label:
        album_fields["label"] = cand.label
    if cand.catalognum:
        album_fields["catalognum"] = cand.catalognum
    if cand.media:
        album_fields["media"] = cand.media
    if cand.barcode:
        album_fields["barcode"] = cand.barcode
    if cand.albumstatus:
        album_fields["albumstatus"] = cand.albumstatus
    if cand.artists:
        album_fields["artist"] = display_artist(cand.artists)

    write_source_values(
        session,
        "musicbrainz",
        "album",
        album.id,
        album_fields,
        confidence=confidence,
        priority=50,
    )

    # Album-level source match.
    release_id = cand.external_ids.get("release")
    if release_id:
        _upsert_source_match(
            session, source.id, "album", album.id, "release", release_id, confidence, now
        )

    rg_id = cand.external_ids.get("release_group")
    if rg_id:
        _upsert_source_match(
            session, source.id, "album", album.id, "release_group", rg_id, confidence, now
        )

    # Track-level source values.
    for tm in match.track_matches:
        if tm.item_index >= len(tracks) or tm.candidate_index >= len(cand.tracks):
            continue
        track = tracks[tm.item_index]
        cand_track = cand.tracks[tm.candidate_index]
        track_confidence = 1.0 - tm.distance

        track_fields: dict[str, str] = {}
        if cand_track.title:
            track_fields["title"] = cand_track.title
        if cand_track.track is not None:
            track_fields["track"] = str(cand_track.track)
        if cand_track.disc is not None:
            track_fields["disc"] = str(cand_track.disc)
        if cand_track.length is not None:
            track_fields["length"] = str(cand_track.length)
        if cand_track.artists:
            track_fields["artist"] = display_artist(cand_track.artists)

        write_source_values(
            session,
            "musicbrainz",
            "track",
            track.id,
            track_fields,
            confidence=track_confidence,
            priority=50,
        )

        rec_id = cand_track.external_ids.get("recording")
        if rec_id:
            _upsert_source_match(
                session, source.id, "track", track.id, "recording", rec_id, track_confidence, now
            )

    # Create pending changes or auto-accept.
    auto_accept = (
        match.recommendation == Recommendation.STRONG or match.distance <= auto_accept_thresh
    )

    if auto_accept:
        merge_entity(session, "album", album.id)
        for track in tracks:
            merge_entity(session, "track", track.id)
    else:
        _create_pending_changes(session, source.id, album, tracks, album_fields, match, now)


def _upsert_source_match(  # noqa: PLR0913
    session: Session,
    source_id: int,
    entity_type: str,
    entity_id: int,
    external_type: str,
    external_id: str,
    confidence: float,
    matched_at: float,
) -> None:
    """Create or update a source match."""
    existing = session.execute(
        select(SourceMatch).where(
            SourceMatch.source_id == source_id,
            SourceMatch.entity_type == entity_type,
            SourceMatch.entity_id == entity_id,
            SourceMatch.external_type == external_type,
        )
    ).scalar_one_or_none()
    if existing:
        existing.external_id = external_id
        existing.confidence = confidence
        existing.matched_at = matched_at
    else:
        session.add(
            SourceMatch(
                source_id=source_id,
                entity_type=entity_type,
                entity_id=entity_id,
                external_type=external_type,
                external_id=external_id,
                confidence=confidence,
                matched_at=matched_at,
            )
        )


def _create_pending_changes(  # noqa: PLR0913
    session: Session,
    source_id: int,
    album: Album,
    _tracks: list[Track],
    album_fields: dict[str, str],
    match: AlbumMatch,
    now: float,
) -> None:
    """Create pending change rows for review."""
    confidence = 1.0 - match.distance

    for field, new_value in album_fields.items():
        old_value = str(getattr(album, field, "")) if hasattr(album, field) else ""
        if old_value != new_value:
            session.add(
                PendingChange(
                    source_id=source_id,
                    entity_type="album",
                    entity_id=album.id,
                    field=field,
                    old_value=old_value,
                    new_value=new_value,
                    confidence=confidence,
                    status="pending",
                    created_at=now,
                )
            )
