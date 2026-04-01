# teebs Data Model v2

Design for the core data model of teebs, a metadata reconciliation engine
for music.

## Changes from v1

v2 adds the **source layer** — the fundamental architectural departure from
beets. The v1 tables (albums, tracks, artists, etc.) become the **merged view**:
a materialized cache computed from underlying source data. The source layer
stores per-field, per-source metadata with confidence scores and provenance.

Key additions:

1. **Sources table** — registry of metadata sources (file_tags, musicbrainz,
   discogs, user, acoustid, plugins).

2. **Per-field source values** — every metadata field can have a value from
   every source. Each value carries a confidence score and timestamp. This is
   the core of the multi-source architecture.

3. **Pending changes queue** — when a source provides new or changed data, it
   enters a queue for review (human or agent) before updating the merged view.

4. **Merge rules** — configurable priority and strategy per source, with
   optional per-field overrides.

See `plans/design-principles.md` for the reasoning behind these decisions.

### Design input (Claude, 2026-03-31)

Beets conflates "should this file enter the library?" with "how confident are
we in the metadata match?" — using confidence as an import gate. This means
unmatched music is unmanaged music, which is the worst outcome for the files
that need management most.

The source layer separates these concerns. Import is unconditional. Confidence
is metadata about metadata, stored per-source and used by merge rules — never
as a gate. A 0.70 match today is stored and available; when a 0.98 match
arrives tomorrow, it supersedes without data loss.

The per-field granularity (rather than per-entity) is essential because sources
disagree at the field level: MB has a great title but wrong year, Discogs has
the right year, the user manually fixed the genre. Per-entity source tracking
would force an all-or-nothing choice.

## Architecture

```
                    Sources (background)
    ┌──────────┬──────────┬──────────┬──────────┐
    │file_tags │musicbrainz│ discogs  │ acoustid │ ...
    └────┬─────┴────┬─────┴────┬─────┴────┬─────┘
         │          │          │          │
         ▼          ▼          ▼          ▼
    ┌─────────────────────────────────────────┐
    │         source_values (per-field)        │
    │  entity + field + source + value + conf  │
    └──────────────────┬──────────────────────┘
                       │
              ┌────────┴────────┐
              │  pending_changes │  (new/changed values awaiting review)
              └────────┬────────┘
                       │
              human / agent / auto-rules
                       │
                       ▼
    ┌─────────────────────────────────────────┐
    │          Merged view (materialized)      │
    │  albums, tracks, artists, recordings,   │
    │  works, release_groups, artist_credits,  │
    │  genres, external_ids                    │
    └─────────────────────────────────────────┘
                       │
              ┌────────┴────────┐
              │  file operations │  (explicit, opt-in)
              │  tag write-back  │
              │  rename / move   │
              └─────────────────┘
```

## Principles

- **Pydantic for validation, SQLAlchemy for storage.** Two separate layers.
- **Proper normalization.** No denormalization of album fields onto tracks.
- **Real columns, not JSON blobs.** The database is queryable with plain SQL.
- **Paths as TEXT, not BLOB.** It's 2026, filesystems are UTF-8.
- **Nullable references over mandatory hierarchy.** ReleaseGroup, Recording, and
  Work are useful when available but never required.
- **Sources are layers, not overwrites.** Every source's data is preserved
  independently. The merged view is computed, not authoritative.
- **Import everything, gate nothing.** Confidence is recorded, not enforced.
- **Non-destructive by default.** File modifications are explicit, separate
  actions — never side effects of import or matching.

## Source Layer

### sources

Registry of metadata sources.

```python
class SourceORM(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)  # "file_tags", "musicbrainz", etc.
    priority: Mapped[int] = mapped_column(default=0)  # higher = wins ties
    enabled: Mapped[bool] = mapped_column(default=True)

    __table_args__ = (
        Index("idx_source_name", "name"),
    )
```

Default sources and suggested priorities (configurable):

| Source | Priority | Notes |
|---|---|---|
| `file_tags` | 10 | Baseline. Always exists. |
| `acoustid` | 20 | Fingerprint-based identification. |
| `musicbrainz` | 50 | Rich structured data. |
| `discogs` | 40 | Strong on physical release details. |
| `lastfm` | 30 | Genres/tags mainly. |
| `user` | 100 | Manual edits always win. |

### source_values

Per-field, per-source metadata values. This is the core table of the source
layer.

```python
class SourceValueORM(Base):
    __tablename__ = "source_values"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]  # "track", "album"
    entity_id: Mapped[int]    # FK to tracks.id or albums.id
    field: Mapped[str]        # "title", "year", "country", etc.
    value: Mapped[str]        # stored as text, interpreted by field type
    confidence: Mapped[float] = mapped_column(default=1.0)  # 0.0–1.0
    fetched_at: Mapped[float] = mapped_column(default=0.0)  # unix timestamp

    source: Mapped[SourceORM] = relationship()

    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "entity_id", "field"),
        Index("idx_sv_entity", "entity_type", "entity_id"),
        Index("idx_sv_source", "source_id"),
        Index("idx_sv_field", "entity_type", "entity_id", "field"),
    )
```

**On value storage:** All values stored as text. Field types are known from
the schema (year is int, title is str, etc.), so the application layer handles
conversion. This keeps the source_values table simple and avoids parallel
typed columns.

**On structured fields (artists, genres):** These are multi-valued and
relational in the merged view, but in the source layer they're stored as
serialized values per source. For example, a `file_tags` source might store
`artists` as `"DJ Koze feat. Apparat"` (raw tag string), while `musicbrainz`
stores it as a JSON array of artist credit objects. The merge logic for
structured fields is more complex than for scalar fields — it must parse
source-specific formats and reconcile into the normalized merged view.

```
source_values examples:

source=file_tags,  entity=track:42, field=title, value="Karma Police"
source=file_tags,  entity=track:42, field=year,  value="1997"
source=musicbrainz, entity=track:42, field=title, value="Karma Police", confidence=0.95
source=musicbrainz, entity=track:42, field=year,  value="1997", confidence=0.95
source=discogs,    entity=track:42, field=year,  value="1998", confidence=0.88
source=user,       entity=track:42, field=year,  value="1997"
```

### source_matches

When a source identifies an entity (e.g., MB matches a track to a recording),
the match itself is recorded with its overall confidence. This is separate from
per-field values — it captures "MB thinks this album is release X" at the
entity level.

```python
class SourceMatchORM(Base):
    __tablename__ = "source_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]  # "track", "album"
    entity_id: Mapped[int]
    external_type: Mapped[str]  # "release", "recording", "master_release", etc.
    external_id: Mapped[str]    # the source's ID for the match
    confidence: Mapped[float] = mapped_column(default=0.0)
    matched_at: Mapped[float] = mapped_column(default=0.0)

    source: Mapped[SourceORM] = relationship()

    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "entity_id", "external_type"),
        Index("idx_sm_entity", "entity_type", "entity_id"),
        Index("idx_sm_external", "source_id", "external_type", "external_id"),
    )
```

```
source_matches examples:

source=musicbrainz, entity=album:7, external_type=release,
    external_id="abc-123", confidence=0.92
source=musicbrainz, entity=album:7, external_type=release_group,
    external_id="def-456", confidence=0.92
source=discogs, entity=album:7, external_type=master_release,
    external_id="12345", confidence=0.85
source=acoustid, entity=track:42, external_type=recording,
    external_id="ghi-789", confidence=0.78
```

### pending_changes

Queue of source-provided changes awaiting review.

```python
class PendingChangeORM(Base):
    __tablename__ = "pending_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[int]
    field: Mapped[str]
    old_value: Mapped[str | None]  # current merged view value (for display)
    new_value: Mapped[str]         # proposed value from source
    confidence: Mapped[float] = mapped_column(default=0.0)
    status: Mapped[str] = mapped_column(default="pending")  # pending, accepted, rejected
    created_at: Mapped[float] = mapped_column(default=0.0)
    reviewed_at: Mapped[float | None]
    reviewed_by: Mapped[str | None]  # "user", "agent:auto-accept", etc.

    source: Mapped[SourceORM] = relationship()

    __table_args__ = (
        Index("idx_pc_status", "status"),
        Index("idx_pc_entity", "entity_type", "entity_id"),
    )
```

## Merge Rules

Merge rules determine how source values are combined into the merged view.
Stored as configuration (YAML/TOML), not in the database.

```yaml
# Example merge config
merge:
  # Default: highest priority source wins
  strategy: priority

  # Per-field overrides
  overrides:
    genre:
      # For genres, combine all sources (union)
      strategy: union
    year:
      # For year, prefer highest confidence regardless of priority
      strategy: highest_confidence
    lyrics:
      # For lyrics, prefer longest non-empty value
      strategy: longest

  # Auto-accept rules (bypass pending queue)
  auto_accept:
    - source: musicbrainz
      min_confidence: 0.95
    - source: user
      # User edits always auto-accepted
      min_confidence: 0.0

  # Auto-reject rules
  auto_reject:
    - source: "*"
      max_confidence: 0.30
```

Merge strategies:

| Strategy | Behaviour |
|---|---|
| `priority` | Highest priority source with a non-empty value wins. Default. |
| `highest_confidence` | Source with highest confidence wins, ignoring priority. |
| `union` | Combine values from all sources (for set-valued fields like genres). |
| `longest` | Longest non-empty value wins (useful for lyrics, comments). |
| `newest` | Most recently fetched value wins. |

## Merged View (Materialized)

The merged view tables are identical to v1. They are the "effective" library
that queries, templates, CLI, and plugins operate on. They are recomputed from
source data when:

- A pending change is accepted
- Merge rules are changed
- A full refresh is triggered

### Entity Hierarchy (unchanged from v1)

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
```

### recordings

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
```

### artists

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

```python
class ArtistCreditORM(Base):
    __tablename__ = "artist_credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    role: Mapped[str] = mapped_column(default="artist")
    credited_name: Mapped[str] = mapped_column(default="")
    join_phrase: Mapped[str] = mapped_column(default="")
    position: Mapped[int] = mapped_column(default=0)

    artist: Mapped[ArtistORM] = relationship()

    __table_args__ = (
        Index("idx_credit_album", "album_id"),
        Index("idx_credit_track", "track_id"),
        Index("idx_credit_artist", "artist_id"),
    )
```

### genres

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

```python
class ExternalIDORM(Base):
    __tablename__ = "external_ids"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    source: Mapped[str]
    kind: Mapped[str]
    value: Mapped[str]

    __table_args__ = (
        Index("idx_ext_lookup", "source", "kind", "value"),
        Index("idx_ext_album", "album_id"),
        Index("idx_ext_track", "track_id"),
    )
```

### flex_attrs

```python
class FlexAttrORM(Base):
    __tablename__ = "flex_attrs"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"))
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    key: Mapped[str]
    value: Mapped[str]
    type: Mapped[str] = mapped_column(default="str")

    __table_args__ = (
        UniqueConstraint("album_id", "track_id", "key"),
        Index("idx_flex_album", "album_id"),
        Index("idx_flex_track", "track_id"),
    )
```

### replaygain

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
    standard: Mapped[str] = mapped_column(default="")

    track: Mapped[TrackORM] = relationship()
```

## Table Summary

### Source layer (new in v2)

| Table | Rows represent |
|---|---|
| `sources` | Registered metadata sources |
| `source_values` | Per-field values from each source, with confidence |
| `source_matches` | Entity-level match identifications per source |
| `pending_changes` | Source changes awaiting review |

### Merged view (materialized, from v1)

| Table | Rows represent |
|---|---|
| `release_groups` | The album concept across editions |
| `albums` | Specific editions/pressings |
| `recordings` | Distinct audio, shared across releases |
| `works` | Compositions, with movement hierarchy |
| `recording_works` | Recording-to-work links |
| `tracks` | Audio files on a specific album |
| `artists` | Deduplicated people/groups |
| `artist_credits` | Who did what, with display info |
| `genres` | Deduplicated genre names |
| `album_genres` | Album-genre junction |
| `track_genres` | Track-genre junction |
| `external_ids` | MusicBrainz, Discogs, ISRC, etc. |
| `flex_attrs` | Plugin custom fields (typed) |
| `replaygain` | Loudness metadata |

## Example: Import + Source Fetch Lifecycle

```
1. User adds files to watched directory (or runs `teebs import /path`)

2. File scan:
   - Track rows created in merged view (path, audio properties)
   - Album row created (grouped by directory or tag heuristics)
   - file_tags source values written for every tag found in files
   - Merged view computed from file_tags (only source available)

3. Background: MusicBrainz lookup
   - acoustid fingerprint → recording match (confidence 0.82)
   - recording → release match (confidence 0.91)
   - source_matches rows created for both
   - source_values rows created for all MB-provided fields
   - Per auto_accept rules:
     - confidence 0.91 > 0.95 threshold? No → pending_changes created
     - (or if 0.96: auto-accepted, merged view updated immediately)

4. Background: Discogs lookup
   - Same pattern: match, source_values, pending_changes

5. User (or agent) reviews pending changes:
   - "MB says year=1997 (conf 0.91), file says 2003. Accept MB?"
   - User accepts → merged view updated, pending_change status=accepted
   - "Discogs says genre=Britpop, MB says genre=Alternative Rock. Accept?"
   - User accepts both → genres merged (union strategy)

6. Later: MB updates release date
   - Background refetch detects change
   - New pending_change: "MB now says month=6 (was month=5)"
   - Agent auto-accepts (confidence > 0.95, existing match)
   - Merged view updated
```

## Example Queries

```sql
-- What does my library look like? (query the merged view, same as v1)
SELECT t.title, a.title AS album, t.path
FROM tracks t
JOIN albums a ON t.album_id = a.id;

-- Where do my sources disagree on year for a specific album?
SELECT s.name AS source, sv.value, sv.confidence
FROM source_values sv
JOIN sources s ON sv.source_id = s.id
WHERE sv.entity_type = 'album'
  AND sv.entity_id = 7
  AND sv.field = 'year';

-- What pending changes need review?
SELECT pc.entity_type, pc.entity_id, pc.field,
       pc.old_value, pc.new_value, pc.confidence,
       s.name AS source
FROM pending_changes pc
JOIN sources s ON pc.source_id = s.id
WHERE pc.status = 'pending'
ORDER BY pc.confidence DESC;

-- How many tracks have no MB match?
SELECT COUNT(*) AS unmatched
FROM tracks t
LEFT JOIN source_matches sm
  ON sm.entity_type = 'track'
  AND sm.entity_id = t.id
  AND sm.source_id = (SELECT id FROM sources WHERE name = 'musicbrainz')
WHERE sm.id IS NULL;

-- Show all source data for a specific track
SELECT s.name AS source, sv.field, sv.value, sv.confidence
FROM source_values sv
JOIN sources s ON sv.source_id = s.id
WHERE sv.entity_type = 'track' AND sv.entity_id = 42
ORDER BY sv.field, s.priority DESC;

-- Queries from v1 still work unchanged on the merged view:
-- editions, recordings across albums, works, movements, artist display
```

## Open Questions

- **Path template system.** How does it work with normalized artists? Probably
  needs a denormalized "display artist" helper.
- **Singleton handling.** Tracks with `album_id = NULL`.
- **Album art.** Single `artpath` vs. multiple images table.
- **Performance.** The source layer adds volume. source_values for a 10k track
  library with 3 sources is ~200k-600k rows. SQLite handles this fine, but
  the merge recomputation needs to be efficient (incremental, not full-table).
- **Structured field merging.** Artists and genres are relational in the merged
  view but serialized in source_values. The merge logic for these fields is
  necessarily more complex than for scalar fields. Needs a clear strategy for
  how e.g. a raw tag string "DJ Koze feat. Apparat" and a MB artist credit
  JSON array get reconciled into ArtistCreditORM rows.
- **Source fetch scheduling.** How often to re-check sources? Per-source
  config? Global schedule? Event-driven (e.g., refetch when user queries
  an entity with stale source data)?
- **Pending change grouping.** When MB provides 15 new field values for an
  album, should those be 15 individual pending changes or one grouped change?
  Grouping is better UX but adds complexity.
- **Agent review interface.** What does the contract look like for an AI agent
  reviewing pending changes? Probably a simple API: list pending, accept/reject
  with reason, bulk operations.
