"""Matching orchestration — LAP assignment, recommendation, tag_album.

Ported from beets' autotag/match.py.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import lap
import numpy as np

from teebs.matcher.distance import album_distance, track_distance
from teebs.matcher.weights import DEFAULT_CONFIG

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from teebs.matcher.weights import MatchConfig
    from teebs.models import AlbumInfo, TrackInfo


# ---------------------------------------------------------------------------
# Data classes for results
# ---------------------------------------------------------------------------


class Recommendation(enum.Enum):
    """Match quality recommendation."""

    STRONG = "strong"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


@dataclass
class TrackMatch:
    """A pairing of a local track index to a candidate track index."""

    item_index: int
    candidate_index: int
    distance: float


@dataclass
class AlbumMatch:
    """Result of matching a set of local tracks against a candidate album."""

    album: AlbumInfo
    distance: float
    track_matches: list[TrackMatch] = field(default_factory=list)
    extra_items: list[int] = field(default_factory=list)
    extra_tracks: list[int] = field(default_factory=list)
    recommendation: Recommendation = Recommendation.NONE


# ---------------------------------------------------------------------------
# LAP assignment
# ---------------------------------------------------------------------------


def assign_items(
    items: Sequence[TrackInfo],
    candidate_tracks: Sequence[TrackInfo],
    config: MatchConfig | None = None,
) -> tuple[list[TrackMatch], list[int], list[int]]:
    """Assign local items to candidate tracks using the LAP solver.

    Returns (matches, extra_item_indices, extra_track_indices).
    """
    cfg = config or DEFAULT_CONFIG
    n_items = len(items)
    n_tracks = len(candidate_tracks)

    if n_items == 0 or n_tracks == 0:
        return (
            [],
            list(range(n_items)),
            list(range(n_tracks)),
        )

    # Build cost matrix.
    cost = np.zeros((n_items, n_tracks))
    for i in range(n_items):
        for j in range(n_tracks):
            dist = track_distance(items[i], candidate_tracks[j], cfg)
            cost[i, j] = dist.distance

    # Solve assignment.
    # lap.lapjv handles non-square matrices via extend_cost.
    _, row_ind, _col_ind = lap.lapjv(cost, extend_cost=True)

    matches: list[TrackMatch] = []
    matched_items: set[int] = set()
    matched_tracks: set[int] = set()

    for i in range(n_items):
        j = row_ind[i]
        if j < n_tracks:
            matches.append(
                TrackMatch(
                    item_index=i,
                    candidate_index=j,
                    distance=cost[i, j],
                )
            )
            matched_items.add(i)
            matched_tracks.add(j)

    extra_items = [i for i in range(n_items) if i not in matched_items]
    extra_tracks = [j for j in range(n_tracks) if j not in matched_tracks]

    return matches, extra_items, extra_tracks


# ---------------------------------------------------------------------------
# Recommendation
# ---------------------------------------------------------------------------


def _recommendation(
    results: list[AlbumMatch],
    config: MatchConfig | None = None,
) -> Recommendation:
    """Determine recommendation based on sorted results."""
    cfg = config or DEFAULT_CONFIG

    if not results:
        return Recommendation.NONE

    best = results[0].distance

    if best <= cfg.strong_rec_thresh:
        return Recommendation.STRONG
    if best <= cfg.medium_rec_thresh:
        # Check gap to second-best.
        if len(results) >= 2:  # noqa: PLR2004
            gap = results[1].distance - best
            if gap >= cfg.rec_gap_thresh:
                return Recommendation.MEDIUM
        else:
            return Recommendation.MEDIUM
    return Recommendation.LOW if best <= 0.5 else Recommendation.NONE  # noqa: PLR2004


# ---------------------------------------------------------------------------
# tag_album — the main entry point
# ---------------------------------------------------------------------------


def tag_album(
    items: Sequence[TrackInfo],
    candidates: Iterable[AlbumInfo],
    config: MatchConfig | None = None,
) -> list[AlbumMatch]:
    """Match local tracks against candidate albums.

    Returns a list of AlbumMatch results, sorted by distance (best first),
    with recommendation set on each.
    """
    cfg = config or DEFAULT_CONFIG
    results: list[AlbumMatch] = []

    for candidate in candidates:
        # Get candidate tracks.
        cand_tracks = candidate.tracks

        # Run LAP assignment.
        matches, extra_items, extra_tracks = assign_items(items, cand_tracks, cfg)

        # Build mapping for album_distance.
        mapping = [(m.item_index, m.candidate_index) for m in matches]

        # Compute album distance.
        dist = album_distance(list(items), candidate, mapping, cfg)

        match = AlbumMatch(
            album=candidate,
            distance=dist.distance,
            track_matches=matches,
            extra_items=extra_items,
            extra_tracks=extra_tracks,
        )
        results.append(match)

    # Sort by distance.
    results.sort(key=lambda m: m.distance)

    # Set recommendations.
    rec = _recommendation(results, cfg)
    for i, result in enumerate(results):
        result.recommendation = rec if i == 0 else Recommendation.NONE

    return results
