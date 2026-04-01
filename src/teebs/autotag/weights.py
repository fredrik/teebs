"""Default weights, thresholds, and constants.

Values taken from beets' config_default.yaml — these are tuned over
years of real-world use.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Various Artists indicators — names that signal a compilation.
VA_ARTISTS = frozenset(
    {
        "various artists",
        "various",
        "va",
        "v/a",
        "v.a.",
        "v.a",
        "various artist",
        "various artists/split",
    }
)


@dataclass
class MatchWeights:
    """Distance weights for track and album comparison."""

    # Track-level weights.
    track_title: float = 3.0
    track_artist: float = 2.0
    track_length: float = 2.0
    track_index: float = 1.0
    track_id: float = 5.0
    medium: float = 1.0

    # Album-level weights.
    artist: float = 3.0
    album: float = 3.0
    album_media: float = 1.0
    mediums: float = 1.0
    year: float = 1.0
    country: float = 0.5
    label: float = 0.5
    catalognum: float = 0.5
    albumdisambig: float = 0.5
    album_id: float = 5.0
    tracks: float = 2.0
    missing_tracks: float = 0.9
    unmatched_tracks: float = 0.6

    def as_dict(self) -> dict[str, float]:
        """Return weights as a plain dict for Distance consumption."""
        return {
            "track_title": self.track_title,
            "track_artist": self.track_artist,
            "track_length": self.track_length,
            "track_index": self.track_index,
            "track_id": self.track_id,
            "medium": self.medium,
            "artist": self.artist,
            "album": self.album,
            "media": self.album_media,
            "mediums": self.mediums,
            "year": self.year,
            "country": self.country,
            "label": self.label,
            "catalognum": self.catalognum,
            "albumdisambig": self.albumdisambig,
            "album_id": self.album_id,
            "tracks": self.tracks,
            "missing_tracks": self.missing_tracks,
            "unmatched_tracks": self.unmatched_tracks,
        }


@dataclass
class MatchConfig:
    """Configuration for the matching algorithm."""

    weights: MatchWeights = field(default_factory=MatchWeights)

    # Recommendation thresholds.
    strong_rec_thresh: float = 0.04
    medium_rec_thresh: float = 0.25
    rec_gap_thresh: float = 0.25

    # Track length comparison tolerances (seconds).
    track_length_grace: float = 10.0
    track_length_max: float = 30.0


DEFAULT_CONFIG = MatchConfig()
