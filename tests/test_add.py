"""Tests for the add workflow — scan, copy, store."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from teebs.add import add_directory
from teebs.db.orm import Track

if TYPE_CHECKING:
    from teebs.db import Database


def _mock_mediafile(_path_str: str) -> MagicMock:
    """Create a mock MediaFile with reasonable defaults."""
    mf = MagicMock()
    mf.title = "Test Track"
    mf.artist = "Test Artist"
    mf.album = "Test Album"
    mf.year = 2024
    mf.track = 1
    mf.disc = 1
    mf.disctitle = ""
    mf.genre = "Rock"
    mf.length = 180.0
    mf.lyrics = ""
    mf.comments = ""
    mf.bpm = None
    mf.initial_key = None
    mf.bitrate = 320000
    mf.bitrate_mode = ""
    mf.samplerate = 44100
    mf.bitdepth = 16
    mf.channels = 2
    mf.format = "FLAC"
    mf.encoder = ""
    return mf


@pytest.fixture
def library_path(tmp_path: Path) -> Path:
    lib = tmp_path / "library"
    lib.mkdir()
    return lib


@pytest.fixture
def source_path(tmp_path: Path) -> Path:
    src = tmp_path / "source" / "Test Artist" / "Test Album"
    src.mkdir(parents=True)
    for i in range(3):
        (src / f"track{i + 1:02d}.flac").write_bytes(b"\x00" * 100)
    return src.parent.parent


def test_add_directory(db: Database, source_path: Path, library_path: Path):
    with (
        patch("teebs.scan.mediafile.MediaFile", side_effect=_mock_mediafile),
        db.session() as session,
    ):
        albums = add_directory(session, source_path, library_path)
        session.commit()

        assert len(albums) == 1
        album = albums[0]
        assert album.title == "Test Album"

        tracks = session.query(Track).filter(Track.album_id == album.id).all()
        assert len(tracks) == 3  # noqa: PLR2004

        # Verify files were copied.
        for track in tracks:
            assert Path(track.path).exists()
            assert str(library_path) in track.path


def test_add_creates_artist(db: Database, source_path: Path, library_path: Path):
    with (
        patch("teebs.scan.mediafile.MediaFile", side_effect=_mock_mediafile),
        db.session() as session,
    ):
        albums = add_directory(session, source_path, library_path)
        session.commit()

        info = albums[0].to_info()
        assert len(info.artists) == 1
        assert info.artists[0].name == "Test Artist"


def test_add_creates_genres(db: Database, source_path: Path, library_path: Path):
    with (
        patch("teebs.scan.mediafile.MediaFile", side_effect=_mock_mediafile),
        db.session() as session,
    ):
        albums = add_directory(session, source_path, library_path)
        session.commit()

        info = albums[0].to_info()
        assert "Rock" in info.genres
