"""Tests for Pydantic models and display_artist."""

from teebs.models import AlbumInfo, ArtistRef, TrackInfo, display_artist


def test_display_artist_single():
    artists = [ArtistRef(name="Radiohead")]
    assert display_artist(artists) == "Radiohead"


def test_display_artist_feat():
    artists = [
        ArtistRef(name="DJ Koze", join_phrase=" feat. "),
        ArtistRef(name="Apparat"),
    ]
    assert display_artist(artists) == "DJ Koze feat. Apparat"


def test_display_artist_credited_name():
    artists = [
        ArtistRef(name="Malik Taylor", credited_name="Phife Dawg"),
    ]
    assert display_artist(artists) == "Phife Dawg"


def test_display_artist_empty():
    assert display_artist([]) == ""


def test_track_info_defaults():
    t = TrackInfo()
    assert t.title == ""
    assert t.artists == []
    assert t.genres == []


def test_album_info_defaults():
    a = AlbumInfo()
    assert a.title == ""
    assert a.comp is False
    assert a.genres == []
