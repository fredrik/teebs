"""Tests for the autotagger - distance, matching, recommendation."""

from __future__ import annotations

from teebs.autotag.distance import Distance, string_dist, track_distance
from teebs.autotag.match import Recommendation, assign_items, tag_album
from teebs.models import AlbumInfo, ArtistRef, TrackInfo


def test_string_dist_identical():
    assert string_dist("Karma Police", "Karma Police") == 0.0


def test_string_dist_different():
    d = string_dist("Karma Police", "Lucky")
    assert d > 0.5  # noqa: PLR2004


def test_string_dist_article_normalization():
    d = string_dist("The Bends", "Bends, The")
    assert d < 0.1  # noqa: PLR2004


def test_string_dist_ampersand():
    d = string_dist("Simon & Garfunkel", "Simon and Garfunkel")
    assert d < 0.1  # noqa: PLR2004


def test_string_dist_feat_removal():
    d = string_dist("Track feat. Artist", "Track")
    assert d < 0.3  # noqa: PLR2004


def test_distance_basic():
    d = Distance({"a": 1.0, "b": 2.0})
    d.add("a", 0.0)
    d.add("b", 1.0)
    assert abs(d.distance - 2.0 / 3.0) < 0.01  # noqa: PLR2004


def test_distance_empty():
    d = Distance()
    assert d.distance == 0.0


def _track(
    title: str, *, track: int = 1, length: float = 200.0, artist: str = "Test"
) -> TrackInfo:
    return TrackInfo(
        title=title,
        artists=[ArtistRef(name=artist)],
        track=track,
        length=length,
    )


def test_track_distance_identical():
    t = _track("Karma Police")
    d = track_distance(t, t)
    assert d.distance < 0.01  # noqa: PLR2004


def test_track_distance_different_title():
    t1 = _track("Karma Police")
    t2 = _track("Lucky")
    d = track_distance(t1, t2)
    assert d.distance > 0.3  # noqa: PLR2004


def test_track_distance_different_length():
    t1 = _track("Karma Police", length=200.0)
    t2 = _track("Karma Police", length=250.0)
    d = track_distance(t1, t2)
    assert d.distance > 0.0
    assert d.distance < 0.5  # noqa: PLR2004


def test_assign_items_simple():
    items = [_track("Track 1", track=1), _track("Track 2", track=2)]
    candidates = [_track("Track 1", track=1), _track("Track 2", track=2)]
    matches, extra_items, extra_tracks = assign_items(items, candidates)
    assert len(matches) == 2  # noqa: PLR2004
    assert len(extra_items) == 0
    assert len(extra_tracks) == 0


def test_assign_items_extra_tracks():
    items = [_track("Track 1")]
    candidates = [_track("Track 1"), _track("Track 2")]
    matches, extra_items, extra_tracks = assign_items(items, candidates)
    assert len(matches) == 1
    assert len(extra_items) == 0
    assert len(extra_tracks) == 1


def test_assign_items_empty():
    matches, _extra_items, _extra_tracks = assign_items([], [])
    assert len(matches) == 0


def _album(title: str, tracks: list[TrackInfo], artist: str = "Test") -> AlbumInfo:
    return AlbumInfo(
        title=title,
        artists=[ArtistRef(name=artist)],
        tracktotal=len(tracks),
        tracks=tracks,
    )


def test_tag_album_exact_match():
    items = [
        _track("Airbag", track=1, artist="Radiohead"),
        _track("Paranoid Android", track=2, artist="Radiohead"),
    ]
    candidate = _album(
        "OK Computer",
        [
            _track("Airbag", track=1, artist="Radiohead"),
            _track("Paranoid Android", track=2, artist="Radiohead"),
        ],
        artist="Radiohead",
    )
    items[0] = items[0].model_copy(update={"album": "OK Computer"})
    items[1] = items[1].model_copy(update={"album": "OK Computer"})

    results = tag_album(items, [candidate])
    assert len(results) == 1
    assert results[0].recommendation in (Recommendation.STRONG, Recommendation.MEDIUM)
    assert results[0].distance < 0.1  # noqa: PLR2004


def test_tag_album_sorts_by_distance():
    items = [_track("Airbag", track=1, artist="Radiohead")]
    good = _album(
        "OK Computer",
        [_track("Airbag", track=1, artist="Radiohead")],
        artist="Radiohead",
    )
    bad = _album(
        "Wrong Album",
        [_track("Wrong Track", track=1, artist="Wrong")],
        artist="Wrong",
    )
    items[0] = items[0].model_copy(update={"album": "OK Computer"})

    results = tag_album(items, [bad, good])
    assert results[0].album.title == "OK Computer"
    assert results[0].distance < results[1].distance


def test_tag_album_no_candidates():
    items = [_track("Test")]
    results = tag_album(items, [])
    assert len(results) == 0
