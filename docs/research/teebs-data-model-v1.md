# teebs Data Model v1

Design for the core data model of teebs, a music manager successor to beets.

## Changes from v0

v1 adds four structural changes based on domain analysis of MusicBrainz,
Discogs, FRBR, and the Music Ontology:

1. **ReleaseGroup** — separates "the album concept" from "a specific edition."
   Enables deduplication across pressings, anniversary editions, regional
   variants. Populated from MB's release group ID during autotagging.

2. **Recording** — the audio itself, independent of which album it appears on.
   Enables "how many copies of this track do I have?" across compilations,
   soundtracks, best-ofs. Populated from MB's recording ID.

3. **Work** — the composition, independent of who performed it. Self-referential
   `parent_id` handles movements (classical) and also enables cover/remix
   tracking for non-classical music. Populated from MB's work ID.

4. **join_phrase on ArtistCredit** — enables lossless reconstruction of
   multi-artist display strings ("X feat. Y", "X & Y", "X, Y and Z") without
   string parsing heuristics.

All four additions are nullable/optional. Nothing breaks when the data isn't
available. They cost nothing for users who don't care, and they're populated
for free during MusicBrainz autotagging.

### Design input (Claude, 2026-03-31)

The v0 model flattened MusicBrainz's hierarchy to Album/Track — same as beets.
This is the "minimal" path. The "full" path would replicate MB's generic
relationship graph locally, which is scope creep for a file manager.

v1 takes the middle path: three small lookup tables (ReleaseGroup, Recording,
Work) with FKs from existing tables, plus one column (join_phrase). This gives
teebs the ability to answer relational questions locally — "what other editions
of this album do I own?", "what other performances of this composition do I
have?", "how many copies of this track exist across my library?" — without
round-tripping to the MB API.

The acid test for music domain models is classical music. Without Work and
sub-works, classical users have no way to group movements or distinguish
composer from performer. The self-referential `parent_id` on Work handles this
with minimal schema complexity. Non-classical users simply never populate it.

## Principles

- **Pydantic for validation, SQLAlchemy for storage.** Two separate layers.
  Pydantic models are the lingua franca of the pipeline — every stage validates
  through them. ORM models are just persistence.
- **Proper normalization.** No denormalization of album fields onto tracks. Artists,
  genres, and external IDs are proper relationships, not flattened columns.
- **Real columns, not JSON blobs.** The database is the integration point — it
  should be queryable with plain SQL by any tool.
- **Paths as TEXT, not BLOB.** It's 2026, filesystems are UTF-8.
- **Nullable references over mandatory hierarchy.** ReleaseGroup, Recording, and
  Work are useful when available but never required. A track with no recording
  reference and an album with no release group still work fine.

## Pipeline Architecture

```
file tags ──→ TrackInfo ──→ plugins ──→ TrackInfo ──→ ORM ──→ SQLite
MusicBrainz ─┘                                        ↑
user edits ────────────────────────────────────────────┘
```

`TrackInfo` / `AlbumInfo` are Pydantic models. They flow through the entire
import and editing pipeline. ORM models accept validated data via
`update_from(info)` and produce it via `to_info()`.

## Entity Hierarchy

```
┌─────────────────┐
│  ReleaseGroup    │  "OK Computer" as a concept
│  mb_id, title    │
└────────┬────────┘
         │ 1:N
┌────────┴────────┐
│     Album        │  specific edition (UK CD, US vinyl, 25th anniv.)
│  + release_group │
└────────┬────────┘
         │ 1:N
┌────────┴────────┐
│     Track        │  position on this album, links to a file
│  + recording_id  │
└────────┬────────┘
         │ N:1
┌────────┴────────┐
│   Recording      │  the audio itself, shared across albums
│  mb_id, title    │
└────────┬────────┘
         │ N:N (recording_works junction)
┌────────┴────────┐
│     Work         │  the composition
│  mb_id, title    │
│  parent_id (self)│  movements / parts
└─────────────────┘
```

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
    join_phrase: str = ""  # " feat. ", " & ", ", ", etc.
    role: str = "artist"
    mb_id: str | None = None


class RecordingRef(BaseModel):
    """Reference to a recording (the audio itself, independent of release)."""
    title: str = ""
    mb_id: str | None = None
    length: float | None = None


class WorkRef(BaseModel):
    """Reference to a work (the composition, independent of performance)."""
    title: str = ""
    mb_id: str | None = None
    parent_mb_id: str | None = None  # for movements


class ReleaseGroupRef(BaseModel):
    """Reference to a release group (the album concept, independent of edition)."""
    title: str = ""
    mb_id: str | None = None
    primary_type: str = ""  # album, single, ep, broadcast, other
    secondary_types: list[str] = []  # compilation, soundtrack, live, remix, dj-mix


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
    recording: RecordingRef | None = None
    works: list[WorkRef] = []
    external_ids: dict[str, str] = {}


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
    release_group: ReleaseGroupRef | None = None
    external_ids: dict[str, str] = {}
```

## SQLAlchemy Models (Storage)

### release_groups

```python
class ReleaseGroupORM(Base):
    __tablename__ = "release_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(unique=True)
    primary_type: Mapped[str] = mapped_column(default="")
    secondary_types: Mapped[str] = mapped_column(default="")  # comma-separated

    albums: Mapped[list["AlbumORM"]] = relationship(back_populates="release_group")

    __table_args__ = (
        Index("idx_rg_title", "title"),
    )
```

### albums

Release-level data. No per-track info, no artist columns.

```python
class AlbumORM(Base):
    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(primary_key=True)
    release_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("release_groups.id")
    )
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
    release_group: Mapped["ReleaseGroupORM | None"] = relationship(
        back_populates="albums"
    )
    tracks: Mapped[list["TrackORM"]] = relationship(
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

### recordings

The audio itself, independent of which album it appears on.

```python
class RecordingORM(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(unique=True)
    length: Mapped[float | None]

    tracks: Mapped[list["TrackORM"]] = relationship(back_populates="recording")
    works: Mapped[list["WorkORM"]] = relationship(
        secondary="recording_works", back_populates="recordings"
    )

    __table_args__ = (
        Index("idx_recording_title", "title"),
    )
```

### works

The composition, independent of who performed it.

```python
class WorkORM(Base):
    __tablename__ = "works"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("works.id"))

    parent: Mapped["WorkORM | None"] = relationship(
        remote_side=[id], back_populates="parts"
    )
    parts: Mapped[list["WorkORM"]] = relationship(back_populates="parent")
    recordings: Mapped[list[RecordingORM]] = relationship(
        secondary="recording_works", back_populates="works"
    )

    __table_args__ = (
        Index("idx_work_title", "title"),
        Index("idx_work_parent", "parent_id"),
    )
```

### recording_works

Junction table linking recordings to works (N:N because a single recording
can contain multiple works, e.g. a medley, and a single work can have many
recordings).

```python
class RecordingWorkORM(Base):
    __tablename__ = "recording_works"

    recording_id: Mapped[int] = mapped_column(
        ForeignKey("recordings.id"), primary_key=True
    )
    work_id: Mapped[int] = mapped_column(
        ForeignKey("works.id"), primary_key=True
    )
```

### tracks

Track-specific data only.

```python
class TrackORM(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    recording_id: Mapped[int | None] = mapped_column(ForeignKey("recordings.id"))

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
    recording: Mapped["RecordingORM | None"] = relationship(back_populates="tracks")
    artist_credits: Mapped[list["ArtistCreditORM"]] = relationship()
    external_ids: Mapped[list["ExternalIDORM"]] = relationship()
    genres: Mapped[list["TrackGenreORM"]] = relationship()

    __table_args__ = (
        Index("idx_track_album_id", "album_id"),
        Index("idx_track_recording_id", "recording_id"),
        Index("idx_track_title", "title"),
    )

    def to_info(self) -> TrackInfo:
        return TrackInfo.model_validate(self, from_attributes=True)

    def update_from(self, info: TrackInfo):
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

Who did what on which album or track, with ordering and display info.

```python
class ArtistCreditORM(Base):
    __tablename__ = "artist_credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    role: Mapped[str] = mapped_column(default="artist")
    credited_name: Mapped[str] = mapped_column(default="")
    join_phrase: Mapped[str] = mapped_column(default="")  # " feat. ", " & ", etc.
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

`join_phrase` is the text that follows this artist in a display string.
For "DJ Koze feat. Apparat": position 0 has `join_phrase=" feat. "`,
position 1 has `join_phrase=""`. Display is reconstructed by concatenating
`credited_name + join_phrase` in position order.

`position` preserves ordering for multi-artist credits.

### genres

Deduplicated genre names with junction tables for albums and tracks.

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

Generic external identifier storage.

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
| `release_groups` | The album concept across editions | Not modeled (mb_releasegroupid on albums) |
| `albums` | Specific editions/pressings | `albums` (44 cols) |
| `recordings` | Distinct audio, shared across releases | Not modeled (mb_trackid on items) |
| `works` | Compositions, with movement hierarchy | Not modeled (mb_workid on items) |
| `recording_works` | Recording-to-work links | Not modeled |
| `tracks` | Audio files on a specific album | `items` (92 cols) |
| `artists` | Deduplicated people/groups | Flattened into 17+ columns |
| `artist_credits` | Who did what, with display info | Same |
| `genres` | Deduplicated genre names | `\0`-delimited strings |
| `album_genres` | Album-genre junction | Same |
| `track_genres` | Track-genre junction | Same |
| `external_ids` | MusicBrainz, Discogs, ISRC, etc. | 15+ `mb_*`/`discogs_*` columns |
| `flex_attrs` | Plugin custom fields (typed) | `item_attributes` / `album_attributes` |
| `replaygain` | Loudness metadata | 6 nullable float columns on items |

## Key Differences from beets

1. **No denormalization.** Album fields live on albums only. Access via
   `track.album.year`, not duplicated onto every track row.
2. **Artists are entities.** One `artists` table, linked via `artist_credits`
   with role, ordering, and join phrase. Not 17 flattened string columns.
3. **Release groups.** "I own OK Computer on CD and vinyl" is a query, not a
   guess. Anniversary editions, regional variants, remasters all group together.
4. **Recordings.** "Karma Police appears on 3 of my albums" is a JOIN, not
   fuzzy title matching.
5. **Works.** "Show me all performances of Clair de Lune I own" works.
   Movements nest via `parent_id`. Non-classical users pay zero cost.
6. **Join phrases.** "DJ Koze feat. Apparat" is reconstructed from data, not
   parsed from a string.
7. **External IDs are generic.** One table for MusicBrainz, Discogs, ISRC,
   AcoustID, ASIN. New sources need zero schema changes.
8. **Genres are normalized.** Junction tables, not delimiter-separated strings.
9. **Flex attrs are typed.** A `type` column means plugins can store integers
   as integers.
10. **Validation is separate from storage.** Pydantic models validate data
    throughout the pipeline. ORM models just persist it.
11. **Alembic for migrations.** Not "add columns, never remove them."

## Example Queries

```sql
-- What editions of "OK Computer" do I own?
SELECT a.title, a.year, a.country, a.media, a.catalognum
FROM albums a
JOIN release_groups rg ON a.release_group_id = rg.id
WHERE rg.title = 'OK Computer';

-- How many copies of "Karma Police" do I have across albums?
SELECT t.title, a.title AS album, t.path
FROM tracks t
JOIN recordings r ON t.recording_id = r.id
JOIN albums a ON t.album_id = a.id
WHERE r.title = 'Karma Police';

-- All performances of Clair de Lune in my library
SELECT r.title AS recording, t.path, a.title AS album
FROM works w
JOIN recording_works rw ON rw.work_id = w.id
JOIN recordings r ON rw.recording_id = r.id
JOIN tracks t ON t.recording_id = r.id
JOIN albums a ON t.album_id = a.id
WHERE w.title = 'Clair de lune';

-- All movements of Beethoven's 9th that I own
SELECT w.title AS movement, r.title AS recording, a.title AS album
FROM works parent
JOIN works w ON w.parent_id = parent.id
JOIN recording_works rw ON rw.work_id = w.id
JOIN recordings r ON rw.recording_id = r.id
JOIN tracks t ON t.recording_id = r.id
JOIN albums a ON t.album_id = a.id
WHERE parent.title LIKE 'Symphony No. 9%'
ORDER BY w.title;

-- Display string for a track's artists
SELECT ac.credited_name, ac.join_phrase
FROM artist_credits ac
WHERE ac.track_id = ? AND ac.role = 'artist'
ORDER BY ac.position;
-- Concatenate: credited_name || join_phrase for each row
```

## Open Questions

- **Path template system.** How does it work with normalized artists? Probably
  needs a denormalized "display artist" helper, e.g.
  `track.display_artist(role="artist")` → `"A Tribe Called Quest"`.
- **Singleton handling.** Tracks with `album_id = NULL`. Do they need their own
  album-level metadata (year, label, etc.) or is that just omitted?
- **Album art.** Keep as `artpath` on albums, or make it another table to
  support multiple images (front, back, booklet)?
- **Performance.** More JOINs than beets and more than v0. Need to verify that
  eager loading (`joinedload` / `selectinload`) keeps common operations fast.
  The new tables are small (one row per unique recording/work/release group)
  so the actual data volume increase is modest.
- **Work population.** Works and recording-work links are only available from
  MusicBrainz for a subset of recordings. How aggressively should the
  autotagger try to fetch these? Lazy (only when user asks) vs eager (always
  during import)?
- **Recording deduplication.** When importing a compilation, should the
  autotagger try to link tracks to existing recordings already in the DB?
  This would enable the "how many copies" query but adds import complexity.
