"""Pydantic models — the pipeline lingua franca.

Every stage validates through these. ORM models convert to/from these via
to_info() and update_from().
"""

from __future__ import annotations

from pydantic import BaseModel


class ArtistRef(BaseModel):
    """Reference to an artist with credit information."""

    name: str
    sort_name: str = ""
    credited_name: str = ""
    join_phrase: str = ""  # " feat. ", " & ", etc.
    role: str = "artist"  # artist, albumartist, composer, remixer, ...
    mb_id: str | None = None


class TrackInfo(BaseModel):
    """Validated track metadata flowing through the pipeline."""

    title: str = ""
    artists: list[ArtistRef] = []
    album: str = ""
    year: int | None = None
    track: int | None = None
    disc: int | None = None
    disctitle: str = ""
    genres: list[str] = []
    length: float | None = None
    lyrics: str = ""
    comments: str = ""
    bpm: int | None = None
    initial_key: str | None = None
    external_ids: dict[str, str] = {}
    data_source: str = ""


class AlbumInfo(BaseModel):
    """Validated album metadata flowing through the pipeline."""

    title: str = ""
    artists: list[ArtistRef] = []
    year: int | None = None
    month: int | None = None
    day: int | None = None
    original_year: int | None = None
    original_month: int | None = None
    original_day: int | None = None
    country: str = ""
    label: str = ""
    catalognum: str = ""
    albumstatus: str = ""
    albumdisambig: str = ""
    comp: bool = False
    disctotal: int | None = None
    tracktotal: int | None = None
    media: str = ""
    script: str = ""
    language: str = ""
    barcode: str = ""
    genres: list[str] = []
    albumtypes: list[str] = []
    tracks: list[TrackInfo] = []
    external_ids: dict[str, str] = {}
    data_source: str = ""


def display_artist(artists: list[ArtistRef]) -> str:
    """Reconstruct a display string from normalized artist credits.

    Example: [ArtistRef(name="DJ Koze", join_phrase=" feat. "),
              ArtistRef(name="Apparat")]
    -> "DJ Koze feat. Apparat"
    """
    if not artists:
        return ""
    parts: list[str] = []
    for artist in artists:
        parts.append(artist.credited_name or artist.name)
        if artist.join_phrase:
            parts.append(artist.join_phrase)
    return "".join(parts)
