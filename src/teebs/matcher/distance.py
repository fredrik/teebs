"""Distance scoring — ported from beets' autotag/distance.py.

Provides:
    Distance — weighted scoring accumulator
    string_dist — normalized string distance with semantic adjustments
    track_distance — compare one local track vs one candidate track
    album_distance — compare local tracks vs one candidate album
"""

from __future__ import annotations

import re

import jellyfish
import unidecode as _unidecode

from teebs.matcher.weights import DEFAULT_CONFIG, VA_ARTISTS, MatchConfig
from teebs.models import AlbumInfo, TrackInfo, display_artist

# ---------------------------------------------------------------------------
# Distance accumulator
# ---------------------------------------------------------------------------


class Distance:
    """Weighted distance accumulator.

    Collects named penalties (each 0.0-1.0), weights them, and
    normalizes to a single 0.0-1.0 score.
    """

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        self._weights = weights or {}
        self._penalties: dict[str, list[float]] = {}

    def _weight(self, key: str) -> float:
        return self._weights.get(key, 1.0)

    @property
    def distance(self) -> float:
        """Compute the weighted, normalized distance."""
        numerator = 0.0
        denominator = 0.0
        for key, penalties in self._penalties.items():
            w = self._weight(key)
            for p in penalties:
                numerator += p * w
                denominator += w
        if denominator == 0.0:
            return 0.0
        return numerator / denominator

    def add(self, key: str, penalty: float) -> None:
        """Add a raw penalty (0.0-1.0) for the given key."""
        self._penalties.setdefault(key, []).append(min(1.0, max(0.0, penalty)))

    def add_equality(self, key: str, value1, value2) -> None:
        """Penalty of 1.0 if values differ, 0.0 if equal."""
        self.add(key, 0.0 if value1 == value2 else 1.0)

    def add_expr(self, key: str, expr: bool) -> None:
        """Penalty of 1.0 if expr is True, 0.0 if False."""
        self.add(key, 1.0 if expr else 0.0)

    def add_number(self, key: str, num1: int | None, num2: int | None) -> None:
        """Penalty based on numeric difference (0.0 if equal, 1.0 if far)."""
        if num1 is None or num2 is None:
            return
        diff = abs(num1 - num2)
        if diff == 0:
            self.add(key, 0.0)
        elif diff <= 1:
            self.add(key, 0.25)
        elif diff <= 3:  # noqa: PLR2004
            self.add(key, 0.5)
        else:
            self.add(key, 1.0)

    def add_ratio(
        self, key: str, num1: float | None, num2: float | None, *, grace: float, max_diff: float
    ) -> None:
        """Penalty based on ratio of two numbers with grace period."""
        if num1 is None or num2 is None:
            return
        diff = abs(num1 - num2)
        if diff <= grace:
            self.add(key, 0.0)
        elif diff >= max_diff:
            self.add(key, 1.0)
        else:
            self.add(key, (diff - grace) / (max_diff - grace))

    def add_string(self, key: str, str1: str, str2: str) -> None:
        """Penalty based on string distance."""
        self.add(key, string_dist(str1, str2))


# ---------------------------------------------------------------------------
# String distance
# ---------------------------------------------------------------------------

# Patterns for semantic adjustments.
_ARTICLE_RE = re.compile(r"^(the|a|an)\s+", re.IGNORECASE)
_ARTICLE_SUFFIX_RE = re.compile(r",\s*(the|a|an)$", re.IGNORECASE)
_AMP_RE = re.compile(r"\s*&\s*")
_PAREN_RE = re.compile(r"\s*\([^)]*\)")
_BRACKET_RE = re.compile(r"\s*\[[^\]]*\]")
_FEAT_RE = re.compile(r"\s*feat(?:\.|uring)\s+.*", re.IGNORECASE)
_EP_SINGLE_RE = re.compile(r"\s*-?\s*\b(EP|single)\b", re.IGNORECASE)
_PART_RE = re.compile(r"\s*,?\s*\bpt\.?\s*\d+\b", re.IGNORECASE)


def _normalize(s: str) -> str:
    """Normalize a string for comparison: lowercase, ASCII, strip articles."""
    s = s.strip().lower()
    # Move trailing article to front: "title, the" -> "the title"
    m = _ARTICLE_SUFFIX_RE.search(s)
    if m:
        article = m.group(1)
        s = article + " " + s[: m.start()]
    # Transliterate to ASCII.
    s = _unidecode.unidecode(s)
    # Normalize ampersands.
    s = _AMP_RE.sub(" and ", s)
    return s.strip()


def _string_dist_basic(str1: str, str2: str) -> float:
    """Normalized Levenshtein distance between two strings."""
    s1 = _normalize(str1)
    s2 = _normalize(str2)
    if not s1 and not s2:
        return 0.0
    if not s1 or not s2:
        return 1.0
    max_len = max(len(s1), len(s2))
    return jellyfish.levenshtein_distance(s1, s2) / max_len


def string_dist(str1: str, str2: str) -> float:
    """String distance with semantic pattern adjustments.

    Applies weighted penalties for parentheticals, feat., EP/single markers,
    and part numbers. Returns the minimum of the basic distance and the
    pattern-adjusted distance.
    """
    base = _string_dist_basic(str1, str2)
    if base == 0.0:
        return 0.0

    # Try removing various patterns from both strings.
    adjustments = [
        (_PAREN_RE, 0.3),
        (_BRACKET_RE, 0.3),
        (_FEAT_RE, 0.1),
        (_EP_SINGLE_RE, 0.0),
        (_PART_RE, 0.2),
    ]
    best = base
    for pattern, weight in adjustments:
        s1 = pattern.sub("", str1).strip()
        s2 = pattern.sub("", str2).strip()
        d = _string_dist_basic(s1, s2)
        adj = d + (1.0 - d) * weight
        best = min(best, adj)

    return best


# ---------------------------------------------------------------------------
# Track distance
# ---------------------------------------------------------------------------


def track_distance(
    item: TrackInfo,
    candidate: TrackInfo,
    config: MatchConfig | None = None,
) -> Distance:
    """Compare one local track against one candidate track.

    Dimensions: title, artist, length, index, medium, track_id.
    """

    cfg = config or DEFAULT_CONFIG
    dist = Distance(cfg.weights.as_dict())

    # Title.
    dist.add_string("track_title", item.title, candidate.title)

    # Artist (flatten from list).
    item_artist = display_artist(item.artists)
    cand_artist = display_artist(candidate.artists)
    # For VA albums, don't penalize artist mismatch.
    if item_artist and cand_artist and item_artist.lower() not in VA_ARTISTS:
        dist.add_string("track_artist", item_artist, cand_artist)

    # Length.
    dist.add_ratio(
        "track_length",
        item.length,
        candidate.length,
        grace=cfg.track_length_grace,
        max_diff=cfg.track_length_max,
    )

    # Track index.
    if item.track is not None and candidate.track is not None:
        dist.add_expr("track_index", item.track != candidate.track)

    # Disc number.
    if item.disc is not None and candidate.disc is not None:
        dist.add_expr("medium", item.disc != candidate.disc)

    # MusicBrainz recording ID (exact match bonus).
    item_id = item.external_ids.get("recording")
    cand_id = candidate.external_ids.get("recording")
    if item_id and cand_id:
        dist.add_expr("track_id", item_id != cand_id)

    return dist


# ---------------------------------------------------------------------------
# Album distance
# ---------------------------------------------------------------------------


def album_distance(  # noqa: PLR0912
    items: list[TrackInfo],
    candidate: AlbumInfo,
    mapping: list[tuple[int, int]],
    config: MatchConfig | None = None,
) -> Distance:
    """Compare local items against a candidate album.

    Args:
        items: local tracks (from file tags)
        candidate: album metadata from a source
        mapping: list of (item_index, candidate_track_index) pairs
            from the LAP solver
        config: matching configuration
    """

    cfg = config or DEFAULT_CONFIG
    dist = Distance(cfg.weights.as_dict())

    # Album-level comparisons use consensus metadata from local tracks.
    local_artist = _consensus_artist(items)
    cand_artist = display_artist(candidate.artists)

    # Artist.
    if local_artist.lower() not in VA_ARTISTS:
        dist.add_string("artist", local_artist, cand_artist)
    elif not candidate.comp:
        dist.add("artist", 0.5)

    # Album title (use first track's album field as consensus).
    local_album = _consensus_album(items)
    dist.add_string("album", local_album, candidate.title)

    # Year.
    local_year = _consensus_year(items)
    dist.add_number("year", local_year, candidate.year)

    # Country, label, catalognum, disambig — string distance if available.
    if candidate.country:
        dist.add_string("country", "", candidate.country)
    if candidate.label:
        dist.add_string("label", "", candidate.label)
    if candidate.catalognum:
        dist.add_string("catalognum", "", candidate.catalognum)
    if candidate.albumdisambig:
        dist.add_string("albumdisambig", "", candidate.albumdisambig)

    # Media.
    if candidate.media:
        dist.add_string("media", "", candidate.media)

    # Disc count.
    if candidate.disctotal is not None:
        local_discs = max((t.disc or 1 for t in items), default=1)
        dist.add_expr("mediums", local_discs != candidate.disctotal)

    # MusicBrainz release ID.
    cand_album_id = candidate.external_ids.get("release")
    if cand_album_id:
        # If any local track has a matching release ID, bonus.
        local_album_ids = {
            t.external_ids.get("release") for t in items if t.external_ids.get("release")
        }
        if local_album_ids:
            dist.add_expr("album_id", cand_album_id not in local_album_ids)

    # Per-track distances (aggregate).
    if mapping:
        cand_tracks = candidate.tracks
        track_dists: list[float] = []
        for item_idx, cand_idx in mapping:
            if item_idx < len(items) and cand_idx < len(cand_tracks):
                td = track_distance(items[item_idx], cand_tracks[cand_idx], cfg)
                track_dists.append(td.distance)
        if track_dists:
            dist.add("tracks", sum(track_dists) / len(track_dists))

    # Missing and unmatched tracks.
    cand_track_count = candidate.tracktotal or 0
    matched_count = len(mapping)
    if cand_track_count > matched_count:
        missing = cand_track_count - matched_count
        dist.add("missing_tracks", missing / max(cand_track_count, 1))
    if len(items) > matched_count:
        unmatched = len(items) - matched_count
        dist.add("unmatched_tracks", unmatched / max(len(items), 1))

    return dist


# ---------------------------------------------------------------------------
# Consensus helpers
# ---------------------------------------------------------------------------


def _consensus_artist(items: list[TrackInfo]) -> str:
    """Extract consensus artist from local tracks."""
    counts: dict[str, int] = {}
    for item in items:
        a = display_artist(item.artists)
        if a:
            counts[a] = counts.get(a, 0) + 1
    if not counts:
        return ""
    return max(counts, key=lambda k: counts[k])


def _consensus_album(items: list[TrackInfo]) -> str:
    """Extract consensus album title from local tracks."""
    counts: dict[str, int] = {}
    for item in items:
        if item.album:
            counts[item.album] = counts.get(item.album, 0) + 1
    if not counts:
        return ""
    return max(counts, key=lambda k: counts[k])


def _consensus_year(items: list[TrackInfo]) -> int | None:
    """Extract consensus year from local tracks."""
    counts: dict[int, int] = {}
    for item in items:
        if item.year:
            counts[item.year] = counts.get(item.year, 0) + 1
    if not counts:
        return None
    return max(counts, key=lambda k: counts[k])
