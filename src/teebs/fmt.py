"""Display formatting for CLI output."""

from __future__ import annotations

from typing import TYPE_CHECKING

from teebs.models import display_artist

if TYPE_CHECKING:
    from teebs.db.orm import Album, Track


def format_duration(seconds: float | None) -> str:
    """Format seconds as M:SS."""
    if seconds is None:
        return "?:??"
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m}:{s:02d}"


def format_album_line(album: Album) -> str:
    """One-line summary of an album for list output."""
    info = album.to_info()
    artist = display_artist(info.artists) or "Unknown Artist"
    year = f" ({album.year})" if album.year else ""
    n_tracks = len(album.tracks)
    genres = ", ".join(info.genres)
    genre_str = f"  [{genres}]" if genres else ""
    return f"  {album.id:>4}  {artist} - {album.title}{year}  ({n_tracks} tracks){genre_str}"


def format_track_line(track: Track, *, show_album: bool = False) -> str:
    """One-line summary of a track for list output."""
    info = track.to_info()
    num = f"{track.track:>2}." if track.track else "  -"
    duration = format_duration(track.length)
    album_part = f"  [{track.album.title}]" if show_album and track.album else ""
    artist = display_artist(info.artists)
    artist_part = f"  ({artist})" if artist else ""
    return f"    {num} {track.title}  {duration}{artist_part}{album_part}"


def format_album_detail(album: Album) -> str:
    """Detailed view of an album for info output."""
    info = album.to_info()
    artist = display_artist(info.artists) or "Unknown Artist"
    lines = [
        f"Album #{album.id}: {artist} - {album.title}",
        "",
    ]

    # Metadata fields.
    fields: list[tuple[str, str]] = [
        ("Year", str(album.year) if album.year else ""),
        ("Country", album.country),
        ("Label", album.label),
        ("Catalog #", album.catalognum),
        ("Media", album.media),
        ("Barcode", album.barcode),
        ("Status", album.albumstatus),
        ("Disambig", album.albumdisambig),
        ("Compilation", "Yes" if album.comp else ""),
        ("Genres", ", ".join(info.genres)),
    ]
    for label, value in fields:
        if value:
            lines.append(f"  {label:>12}: {value}")

    # External IDs.
    if info.external_ids:
        lines.append("")
        lines.append("  External IDs:")
        for kind, value in info.external_ids.items():
            lines.append(f"    {kind}: {value}")

    # Track listing.
    lines.append("")
    lines.append(f"  Tracks ({len(album.tracks)}):")
    lines.extend(
        format_track_line(track)
        for track in sorted(album.tracks, key=lambda t: (t.disc or 0, t.track or 0))
    )

    return "\n".join(lines)


def format_track_detail(track: Track) -> str:
    """Detailed view of a track for info output."""
    info = track.to_info()
    artist = display_artist(info.artists)
    lines = [
        f"Track #{track.id}: {track.title}",
        "",
    ]

    fields: list[tuple[str, str]] = [
        ("Artist", artist),
        ("Album", info.album),
        ("Track #", str(track.track) if track.track else ""),
        ("Disc #", str(track.disc) if track.disc else ""),
        ("Duration", format_duration(track.length)),
        ("Year", str(info.year) if info.year else ""),
        ("Genres", ", ".join(info.genres)),
        ("BPM", str(track.bpm) if track.bpm else ""),
        ("Key", track.initial_key or ""),
    ]
    for label, value in fields:
        if value:
            lines.append(f"  {label:>12}: {value}")

    # Audio properties.
    lines.append("")
    lines.append("  Audio:")
    audio_fields: list[tuple[str, str]] = [
        ("Format", track.format),
        ("Bitrate", f"{track.bitrate // 1000}k" if track.bitrate else ""),
        ("Sample rate", f"{track.samplerate} Hz" if track.samplerate else ""),
        ("Bit depth", f"{track.bitdepth}-bit" if track.bitdepth else ""),
        ("Channels", str(track.channels) if track.channels else ""),
    ]
    for label, value in audio_fields:
        if value:
            lines.append(f"    {label:>13}: {value}")

    # Path.
    lines.append("")
    lines.append(f"  Path: {track.path}")

    # External IDs.
    if info.external_ids:
        lines.append("")
        lines.append("  External IDs:")
        for kind, value in info.external_ids.items():
            lines.append(f"    {kind}: {value}")

    return "\n".join(lines)
