# teebs Data Model v0

Design for the core data model of teebs, a music manager successor to beets.

## Principles

- **Pydantic for validation, SQLAlchemy for storage.** Two separate layers.
  Pydantic models are the lingua franca of the pipeline — every stage validates
  through them. ORM models are just persistence.
- **Proper normalization.** No denormalization of album fields onto tracks. Artists,
  genres, and external IDs are proper relationships, not flattened columns.
- **Real columns, not JSON blobs.** The database is the integration point — it
  should be queryable with plain SQL by any tool.
- **Paths as TEXT, not BLOB.** It's 2026, filesystems are UTF-8.

## Pipeline Architecture

```
file tags ──→ TrackInfo ──→ plugins ──→ TrackInfo ──→ ORM ──→ SQLite
MusicBrainz ─┘                                        ↑
user edits ────────────────────────────────────────────┘
```

`TrackInfo` / `AlbumInfo` are Pydantic models. They flow through the entire
import and editing pipeline. ORM models accept validated data via
`update_from(info)` and produce it via `to_info()`.

## Pydantic Models (Validation + Pipeline)

```python
from pydantic import BaseModel, Field
from typing import Annotated

Year = Annotated[int | None, Field(ge=1000, le=2999)]
TrackNum = Annotated[int | None, Field(ge=0)]


class ArtistRef(BaseModel):
    name: str
    sort_name: str = ""
    credited_name: str = ""
    role: str = "artist"  # artist, albumartist, composer, remixer, lyricist, arranger
    mb_id: str | None = None


class TrackInfo(BaseModel):
    title: str = ""
    artists: list[ArtistRef] = []
    album: str = ""
    year: Year = None
    track: TrackNum = None
    disc: TrackNum = None
    disctitle: str = ""
    genres: list[str] = []
    length: float | None = None
    lyrics: str = ""
    comments: str = ""
    bpm: int | None = None
    initial_key: str | None = None
    external_ids: dict[str, str] = {}  # {"musicbrainz:recording": "uuid", "isrc": "XX..."}


class AlbumInfo(BaseModel):
    title: str = ""
    artists: list[ArtistRef] = []
    year: Year = None
    month: int | None = None
    day: int | None = None
    original_year: Year = None
    original_month: int | None = None
    original_day: int | None = None
    country: str = ""
    label: str = ""
    catalognum: str = ""
    albumstatus: str = ""
    albumdisambig: str = ""
    comp: bool = False
    disctotal: int | None = None
    tracktotal: int | None = None
    media: str = ""
    script: str = ""
    language: str = ""
    barcode: str = ""
    genres: list[str] = []
    albumtypes: list[str] = []
    external_ids: dict[str, str] = {}
```

## SQLAlchemy Models (Storage)

### tracks

Track-specific data only. ~18 columns.

```python
class TrackORM(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))

    # Track metadata
    title: Mapped[str] = mapped_column(default="")
    track: Mapped[int | None]
    disc: Mapped[int | None]
    disctitle: Mapped[str] = mapped_column(default="")
    lyrics: Mapped[str] = mapped_column(default="")
    comments: Mapped[str] = mapped_column(default="")
    bpm: Mapped[int | None]
    initial_key: Mapped[str | None]
    length: Mapped[float | None]

    # Audio properties (read-only from file)
    bitrate: Mapped[int | None]
    bitrate_mode: Mapped[str] = mapped_column(default="")
    samplerate: Mapped[int | None]
    bitdepth: Mapped[int | None]
    channels: Mapped[int | None]
    format: Mapped[str] = mapped_column(default="")
    encoder: Mapped[str] = mapped_column(default="")

    # Housekeeping
    mtime: Mapped[float] = mapped_column(default=0.0)
    added: Mapped[float] = mapped_column(default=0.0)

    # Relationships
    album: Mapped["AlbumORM | None"] = relationship(back_populates="tracks")
    artist_credits: Mapped[list["ArtistCreditORM"]] = relationship()
    external_ids: Mapped[list["ExternalIDORM"]] = relationship()
    genres: Mapped[list["TrackGenreORM"]] = relationship()

    __table_args__ = (
        Index("idx_track_album_id", "album_id"),
        Index("idx_track_title", "title"),
    )

    def to_info(self) -> TrackInfo:
        return TrackInfo.model_validate(self, from_attributes=True)

    def update_from(self, info: TrackInfo):
        for key, val in info.model_dump(exclude_unset=True).items():
            if hasattr(self, key):
                setattr(self, key, val)
```

### albums

Release-level data. No per-track info, no artist columns.

```python
class AlbumORM(Base):
    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    year: Mapped[int | None]
    month: Mapped[int | None]
    day: Mapped[int | None]
    original_year: Mapped[int | None]
    original_month: Mapped[int | None]
    original_day: Mapped[int | None]
    country: Mapped[str] = mapped_column(default="")
    label: Mapped[str] = mapped_column(default="")
    catalognum: Mapped[str] = mapped_column(default="")
    albumstatus: Mapped[str] = mapped_column(default="")
    albumdisambig: Mapped[str] = mapped_column(default="")
    comp: Mapped[bool] = mapped_column(default=False)
    disctotal: Mapped[int | None]
    tracktotal: Mapped[int | None]
    media: Mapped[str] = mapped_column(default="")
    script: Mapped[str] = mapped_column(default="")
    language: Mapped[str] = mapped_column(default="")
    barcode: Mapped[str] = mapped_column(default="")
    artpath: Mapped[str | None]
    added: Mapped[float] = mapped_column(default=0.0)

    # Relationships
    tracks: Mapped[list[TrackORM]] = relationship(
        back_populates="album", cascade="all, delete-orphan"
    )
    artist_credits: Mapped[list["ArtistCreditORM"]] = relationship()
    external_ids: Mapped[list["ExternalIDORM"]] = relationship()
    genres: Mapped[list["AlbumGenreORM"]] = relationship()
    albumtypes: Mapped[list["AlbumTypeORM"]] = relationship()

    def to_info(self) -> AlbumInfo:
        return AlbumInfo.model_validate(self, from_attributes=True)

    def update_from(self, info: AlbumInfo):
        for key, val in info.model_dump(exclude_unset=True).items():
            if hasattr(self, key):
                setattr(self, key, val)
```

### artists

Deduplicated artist entities.

```python
class ArtistORM(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    sort_name: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(unique=True)

    __table_args__ = (
        Index("idx_artist_name", "name"),
    )
```

### artist_credits

Who did what on which album or track. Replaces beets' `artist`,
`artists`, `artist_sort`, `artists_sort`, `artist_credit`,
`artists_credit`, `albumartist`, `albumartists`, `albumartist_sort`,
`albumartists_sort`, `albumartist_credit`, `albumartists_credit`,
`composer`, `composer_sort`, `lyricist`, `arranger`, `remixer` columns.

```python
class ArtistCreditORM(Base):
    __tablename__ = "artist_credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    role: Mapped[str] = mapped_column(default="artist")
    credited_name: Mapped[str] = mapped_column(default="")
    position: Mapped[int] = mapped_column(default=0)

    artist: Mapped[ArtistORM] = relationship()

    __table_args__ = (
        Index("idx_credit_album", "album_id"),
        Index("idx_credit_track", "track_id"),
        Index("idx_credit_artist", "artist_id"),
    )
```

`role` values: `"artist"`, `"albumartist"`, `"composer"`, `"remixer"`,
`"lyricist"`, `"arranger"`, `"conductor"`, `"producer"`, etc.

`credited_name` allows "Phife Dawg" on one album and "Malik Taylor" on another,
while both point to the same `ArtistORM` row.

`position` preserves ordering for multi-artist credits.

### genres

Deduplicated genre names with junction tables for albums and items.

```python
class GenreORM(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class AlbumGenreORM(Base):
    __tablename__ = "album_genres"

    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id"), primary_key=True)

    genre: Mapped[GenreORM] = relationship()


class TrackGenreORM(Base):
    __tablename__ = "track_genres"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id"), primary_key=True)

    genre: Mapped[GenreORM] = relationship()
```

### external_ids

Replaces beets' `mb_trackid`, `mb_albumid`, `mb_artistid`,
`mb_albumartistid`, `mb_albumartistids`, `mb_releasetrackid`,
`mb_releasegroupid`, `mb_workid`, `discogs_albumid`, `discogs_artistid`,
`discogs_labelid`, `asin`, `isrc`, `acoustid_id`, `acoustid_fingerprint`,
`barcode` — all one pattern.

```python
class ExternalIDORM(Base):
    __tablename__ = "external_ids"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    source: Mapped[str]   # "musicbrainz", "discogs", "acoustid", "isrc", "asin"
    kind: Mapped[str]     # "release", "recording", "artist", "release_group", "work", "fingerprint"
    value: Mapped[str]

    __table_args__ = (
        Index("idx_ext_lookup", "source", "kind", "value"),
        Index("idx_ext_album", "album_id"),
        Index("idx_ext_track", "track_id"),
    )
```

### flex_attrs

For plugin-defined custom fields. Unlike beets, values are typed via a
`type` column.

```python
class FlexAttrORM(Base):
    __tablename__ = "flex_attrs"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    key: Mapped[str]
    value: Mapped[str]
    type: Mapped[str] = mapped_column(default="str")  # str, int, float, bool, json

    __table_args__ = (
        UniqueConstraint("album_id", "track_id", "key"),
        Index("idx_flex_album", "album_id"),
        Index("idx_flex_track", "track_id"),
    )
```

### replaygain

Separated out because it's a distinct concern — audio loudness metadata that
gets recalculated independently.

```python
class ReplayGainORM(Base):
    __tablename__ = "replaygain"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), primary_key=True)
    track_gain: Mapped[float | None]
    track_peak: Mapped[float | None]
    album_gain: Mapped[float | None]
    album_peak: Mapped[float | None]
    r128_track_gain: Mapped[float | None]
    r128_album_gain: Mapped[float | None]
    standard: Mapped[str] = mapped_column(default="")  # "replaygain", "r128"

    track: Mapped[TrackORM] = relationship()
```

## Table Summary

| Table | Rows represent | Replaces in beets |
|---|---|---|
| `tracks` | Audio files (~18 cols) | `items` (92 cols) |
| `albums` | Releases (~22 cols) | `albums` (44 cols) |
| `artists` | Deduplicated people/groups | Flattened into 17+ columns on items/albums |
| `artist_credits` | Who did what on which release/track | Same |
| `genres` | Deduplicated genre names | `\0`-delimited strings |
| `album_genres` | Album-genre junction | Same |
| `track_genres` | Track-genre junction | Same |
| `external_ids` | MusicBrainz, Discogs, ISRC, etc. | 15+ `mb_*`/`discogs_*` columns |
| `flex_attrs` | Plugin custom fields (typed) | `item_attributes` / `album_attributes` (untyped) |
| `replaygain` | Loudness metadata | 6 nullable float columns on items/tracks |

## Key Differences from Beets

1. **No denormalization.** Album fields live on albums only. Access via
   `track.album.year`, not duplicated onto every track row.
2. **Artists are entities.** One `artists` table, linked via `artist_credits`
   with role and ordering. Not 17 flattened string columns.
3. **External IDs are generic.** One table for MusicBrainz, Discogs, ISRC,
   AcoustID, ASIN. New sources need zero schema changes.
4. **Genres are normalized.** Junction tables, not delimiter-separated strings.
5. **Flex attrs are typed.** A `type` column means plugins can store integers
   as integers.
6. **Validation is separate from storage.** Pydantic models validate data
   throughout the pipeline. ORM models just persist it.
7. **Alembic for migrations.** Not "add columns, never remove them."

## Open Questions

- **Path template system.** How does it work with normalized artists? Probably
  needs a denormalized "display artist" helper, e.g.
  `track.display_artist(role="artist")` → `"A Tribe Called Quest"`.
- **Singleton handling.** Tracks with `album_id = NULL`. Do they need their own
  album-level metadata (year, label, etc.) or is that just omitted?
- **Album art.** Keep as `artpath` on albums, or make it another table to
  support multiple images (front, back, booklet)?
- **Work / recording abstraction.** MusicBrainz distinguishes works, recordings,
  and tracks. Do we model that hierarchy or keep it flat?
- **Performance.** More JOINs than beets. Need to verify that eager loading
  (`joinedload` / `selectinload`) keeps common operations fast.
