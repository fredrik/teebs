"""Autotagger — port of beets' matching algorithms.

Public API:
    tag_album() — match local tracks against candidate albums
    Recommendation — match quality enum
    AlbumMatch — result of matching an album
    TrackMatch — a single track pairing within an album match
"""

from teebs.autotag.match import AlbumMatch, Recommendation, TrackMatch, tag_album

__all__ = ["AlbumMatch", "Recommendation", "TrackMatch", "tag_album"]
