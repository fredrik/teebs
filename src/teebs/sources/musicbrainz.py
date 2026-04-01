"""MusicBrainz metadata source via musicbrainzngs."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import musicbrainzngs

from teebs.models import AlbumInfo, ArtistRef, TrackInfo

if TYPE_CHECKING:
    from collections.abc import Iterator

log = logging.getLogger(__name__)

# Configure musicbrainzngs.
musicbrainzngs.set_useragent("teebs", "0.1.0", "https://github.com/teebs/teebs")


def _safe_get(d: dict, *keys: str, default: str = "") -> str:
    """Safely traverse nested dicts."""
    for key in keys:
        if not isinstance(d, dict):
            return default
        d = d.get(key, default)
    return str(d) if d is not None else default


def _parse_artist_credits(ac_list: list[dict]) -> list[ArtistRef]:
    """Parse MusicBrainz artist-credit into ArtistRef list."""
    refs: list[ArtistRef] = []
    for entry in ac_list:
        if isinstance(entry, str):
            # Join phrase entries are plain strings.
            if refs:
                refs[-1] = refs[-1].model_copy(update={"join_phrase": entry})
            continue
        artist_data = entry.get("artist", {})
        refs.append(
            ArtistRef(
                name=entry.get("name", artist_data.get("name", "")),
                sort_name=artist_data.get("sort-name", ""),
                mb_id=artist_data.get("id"),
            )
        )
    return refs


def _parse_track_list(medium_list: list[dict]) -> list[TrackInfo]:
    """Parse MB medium-list into flat list of TrackInfo."""
    tracks: list[TrackInfo] = []
    for medium in medium_list:
        disc_num = medium.get("position")
        for track in medium.get("track-list", []):
            recording = track.get("recording", {})
            artists = _parse_artist_credits(recording.get("artist-credit", []))
            length_ms = recording.get("length") or track.get("length")
            length = float(length_ms) / 1000.0 if length_ms else None

            external_ids: dict[str, str] = {}
            if rec_id := recording.get("id"):
                external_ids["recording"] = rec_id

            tracks.append(
                TrackInfo(
                    title=recording.get("title", track.get("title", "")),
                    artists=artists,
                    track=_int_or_none(track.get("position") or track.get("number")),
                    disc=_int_or_none(disc_num),
                    length=length,
                    external_ids=external_ids,
                    data_source="musicbrainz",
                )
            )
    return tracks


def _parse_release(release: dict) -> AlbumInfo:
    """Parse a MB release dict into AlbumInfo."""
    artists = _parse_artist_credits(release.get("artist-credit", []))

    external_ids: dict[str, str] = {}
    if release_id := release.get("id"):
        external_ids["release"] = release_id
    rg = release.get("release-group", {})
    rg_id = rg.get("id") if isinstance(rg, dict) else None
    if rg_id:
        external_ids["release_group"] = rg_id

    date = release.get("date", "")
    year, month, day = _parse_date(date)

    medium_list = release.get("medium-list", [])
    tracks = _parse_track_list(medium_list)

    # Count discs and tracks.
    disctotal = len(medium_list) if medium_list else None
    tracktotal = sum(int(m.get("track-count", 0)) for m in medium_list) if medium_list else None

    # Media type from first medium.
    media = medium_list[0].get("format", "") if medium_list else ""

    return AlbumInfo(
        title=release.get("title", ""),
        artists=artists,
        year=year,
        month=month,
        day=day,
        country=release.get("country", ""),
        label=_extract_label(release),
        catalognum=_extract_catalognum(release),
        albumstatus=release.get("status", ""),
        albumdisambig=release.get("disambiguation", ""),
        media=media,
        disctotal=disctotal,
        tracktotal=tracktotal,
        barcode=release.get("barcode", ""),
        tracks=tracks,
        external_ids=external_ids,
        data_source="musicbrainz",
    )


def _extract_label(release: dict) -> str:
    """Extract label name from release."""
    label_info = release.get("label-info-list", [])
    if label_info:
        label = label_info[0].get("label", {})
        return label.get("name", "")
    return ""


def _extract_catalognum(release: dict) -> str:
    """Extract catalog number from release."""
    label_info = release.get("label-info-list", [])
    if label_info:
        return label_info[0].get("catalog-number", "")
    return ""


def _parse_date(date_str: str) -> tuple[int | None, int | None, int | None]:
    """Parse a date string like '1997-06-16' into (year, month, day)."""
    parts = date_str.split("-") if date_str else []
    year = _int_or_none(parts[0]) if len(parts) >= 1 else None
    month = _int_or_none(parts[1]) if len(parts) >= 2 else None  # noqa: PLR2004
    day = _int_or_none(parts[2]) if len(parts) >= 3 else None  # noqa: PLR2004
    return year, month, day


def _int_or_none(val) -> int | None:
    """Convert to int or return None."""
    if val is None:
        return None
    try:
        return int(val)
    except Exception:
        return None


class MusicBrainzSource:
    """MusicBrainz metadata source."""

    def search_albums(self, artist: str, album: str, *, va: bool = False) -> Iterator[AlbumInfo]:
        """Search MusicBrainz for album candidates."""
        try:
            query = f'release:"{album}"'
            if artist and not va:
                query += f' AND artist:"{artist}"'

            result = musicbrainzngs.search_releases(query=query, limit=5)
            release_list = result.get("release-list", [])

            for release_stub in release_list:
                release_id = release_stub.get("id")
                if not release_id:
                    continue
                full = self.album_by_id(release_id)
                if full is not None:
                    yield full

        except musicbrainzngs.WebServiceError:
            log.exception("MusicBrainz search failed")

    def search_tracks(self, artist: str, title: str) -> Iterator[TrackInfo]:
        """Search MusicBrainz for track candidates."""
        try:
            query = f'recording:"{title}"'
            if artist:
                query += f' AND artist:"{artist}"'

            result = musicbrainzngs.search_recordings(query=query, limit=5)
            for rec in result.get("recording-list", []):
                artists = _parse_artist_credits(rec.get("artist-credit", []))
                length_ms = rec.get("length")
                length = float(length_ms) / 1000.0 if length_ms else None

                external_ids: dict[str, str] = {}
                if rec_id := rec.get("id"):
                    external_ids["recording"] = rec_id

                yield TrackInfo(
                    title=rec.get("title", ""),
                    artists=artists,
                    length=length,
                    external_ids=external_ids,
                    data_source="musicbrainz",
                )

        except musicbrainzngs.WebServiceError:
            log.exception("MusicBrainz track search failed")

    def album_by_id(self, release_id: str) -> AlbumInfo | None:
        """Fetch a specific release by ID with full details."""
        try:
            result = musicbrainzngs.get_release_by_id(
                release_id,
                includes=[
                    "artists",
                    "recordings",
                    "release-groups",
                    "labels",
                    "media",
                    "artist-credits",
                ],
            )
            return _parse_release(result.get("release", {}))
        except musicbrainzngs.WebServiceError:
            log.exception("MusicBrainz release lookup failed for %s", release_id)
            return None
