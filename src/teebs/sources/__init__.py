"""Metadata source protocol and implementations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterator

    from teebs.models import AlbumInfo, TrackInfo


@runtime_checkable
class MetadataSource(Protocol):
    """Protocol for metadata source plugins."""

    def search_albums(self, artist: str, album: str, *, va: bool = False) -> Iterator[AlbumInfo]:
        """Search for album candidates."""
        ...

    def search_tracks(self, artist: str, title: str) -> Iterator[TrackInfo]:
        """Search for track candidates."""
        ...

    def album_by_id(self, release_id: str) -> AlbumInfo | None:
        """Fetch a specific album by its source ID."""
        ...
