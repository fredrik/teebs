"""Directory scanning and tag reading."""

from __future__ import annotations

from typing import TYPE_CHECKING

import mediafile

from teebs.models import AlbumInfo, ArtistRef, TrackInfo

if TYPE_CHECKING:
    from pathlib import Path

# Audio extensions we recognize.
AUDIO_EXTENSIONS = frozenset(
    {
        ".mp3",
        ".flac",
        ".ogg",
        ".opus",
        ".m4a",
        ".wma",
        ".wav",
        ".aiff",
        ".aif",
        ".ape",
        ".wv",
        ".mpc",
        ".dsf",
    }
)


def is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTENSIONS


def read_tags(path: Path) -> TrackInfo:
    """Read tags from an audio file into a TrackInfo."""
    mf = mediafile.MediaFile(str(path))

    artists: list[ArtistRef] = []
    if mf.artist:
        artists.append(ArtistRef(name=mf.artist))

    genres: list[str] = []
    if mf.genre:
        genres.append(mf.genre)

    return TrackInfo(
        title=mf.title or "",
        artists=artists,
        album=mf.album or "",
        year=mf.year,
        track=mf.track,
        disc=mf.disc,
        disctitle=mf.disctitle or "",
        genres=genres,
        length=mf.length,
        lyrics=mf.lyrics or "",
        comments=mf.comments or "",
        bpm=mf.bpm,
        initial_key=mf.initial_key,
        data_source="file_tags",
    )


def read_audio_properties(path: Path) -> dict:
    """Read audio properties (bitrate, samplerate, etc.) from a file."""
    mf = mediafile.MediaFile(str(path))
    return {
        "bitrate": mf.bitrate,
        "bitrate_mode": getattr(mf, "bitrate_mode", "") or "",
        "samplerate": mf.samplerate,
        "bitdepth": mf.bitdepth,
        "channels": mf.channels,
        "format": mf.format or "",
        "encoder": getattr(mf, "encoder", "") or "",
        "length": mf.length,
    }


def scan_directory(path: Path) -> dict[Path, list[Path]]:
    """Walk a directory, group audio files by parent directory.

    Returns {directory: [audio_file_paths]} — each directory is treated as
    one album.
    """
    albums: dict[Path, list[Path]] = {}
    for file in sorted(path.rglob("*")):
        if file.is_file() and is_audio_file(file):
            albums.setdefault(file.parent, []).append(file)
    return albums


def album_info_from_tracks(track_infos: list[TrackInfo]) -> AlbumInfo:
    """Derive album-level metadata from a list of track infos.

    Uses the first track's album-level fields as the album info.
    """
    if not track_infos:
        return AlbumInfo()

    first = track_infos[0]

    # Collect all unique artists across tracks for album artists.
    seen_artists: dict[str, ArtistRef] = {}
    for ti in track_infos:
        for a in ti.artists:
            if a.name not in seen_artists:
                seen_artists[a.name] = a

    # Collect all genres.
    all_genres: list[str] = []
    seen_genres: set[str] = set()
    for ti in track_infos:
        for g in ti.genres:
            if g not in seen_genres:
                seen_genres.add(g)
                all_genres.append(g)

    return AlbumInfo(
        title=first.album,
        artists=list(seen_artists.values()),
        year=first.year,
        genres=all_genres,
        tracktotal=len(track_infos),
        data_source="file_tags",
    )
