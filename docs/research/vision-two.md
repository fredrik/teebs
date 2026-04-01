# teebs — Consolidated Vision for v0.1

A music library manager successor to [beets](https://github.com/beetbox/beets). This document consolidates all research and design work into a single actionable vision for the first implementation.

---

## Why teebs exists

Beets is a 15-year-old project carrying deep structural debt:

- **92-column Item table, 44-column Album table** — massive denormalization where album metadata is copied onto every track row (33 fields via `item_keys`)
- **No Artist entity** — 17+ artist-related string columns instead of a normalized table. The 2023–2025 multi-value artist work added 10 more delimiter-separated columns rather than fixing the model
- **Multi-value fields stored as delimiter-separated strings** — `\0` for artists/genres, `"; "` for albumtypes. No junction tables, no SQL queryability
- **Paths as BLOBs** — makes the DB impossible to query with standard tools
- **No foreign keys, no indices** on common query fields — all text searches are full table scans
- **Columns never removed** — schema only grows via `ALTER TABLE ADD COLUMN`
- **Flex attrs are untyped** — all TEXT regardless of actual type
- **Import is monolithic** — add, match, tag, move files are one inseparable step

teebs fixes these by starting clean with a normalized schema, proper separation of concerns, and modern Python tooling.

---

## Design Principles

1. **Pydantic for validation, SQLAlchemy for storage.** Two separate layers. Pydantic models (`TrackInfo`, `AlbumInfo`) are the pipeline lingua franca. ORM models are just persistence.
2. **Proper normalization.** Artists, genres, and external IDs are relationships — not flattened columns or delimiter-separated strings.
3. **Real columns, not JSON blobs.** The DB should be queryable with plain SQL by any tool.
4. **Paths as TEXT, not BLOB.** It's 2026.
5. **Albums are the primary unit.** A single track is just an album with one track. No special "singleton" concept.
6. **Preserve everything.** Original tags, match metadata, user overrides — layered with clear precedence.
7. **Opinionated defaults.** One good way, not ten configurable ways.
8. **Decomposed import.** Add to library, match metadata, tag files, move files are independent steps.

---

## Architecture

### Pipeline Flow

```
file tags ──→ TrackInfo ──→ plugins ──→ TrackInfo ──→ ORM ──→ SQLite
MusicBrainz ─┘                                        ↑
user edits ────────────────────────────────────────────┘
```

### Layer Stack

| Layer | teebs | Replaces in beets | Tech |
|-------|-------|-------------------|------|
| **Storage** | SQLAlchemy ORM + SQLite | `dbcore/` (hand-rolled SQLite) | SQLAlchemy 2.0, Alembic |
| **Validation** | Pydantic models | `autotag/hooks.py` AlbumInfo/TrackInfo | Pydantic v2 |
| **Import Pipeline** | Decomposed state machine | `importer/` (monolithic generator pipeline) | Sequential for v0.1 |
| **Autotagger** | MusicBrainz only (v0.1) | `autotag/` (LAP matching, distance scoring) | `musicbrainzngs`, scipy LAP |
| **Tag I/O** | `mediafile` | `mediafile` (extracted from beets) | Same lib |
| **Plugin System** | Event bus + entry points | `plugins.py` | Simple for v0.1 |
| **CLI** | `click` | Custom optparse framework | click |
| **Config** | Single YAML | `confuse` | PyYAML or tomllib |

---

## Normalized Schema (10 tables)

Replaces beets' 2 flat tables (92+44 columns) + 2 EAV tables with 10 properly normalized tables.

### Core Entities

**`tracks`** (~18 columns) — one row per audio file

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `path` | text UNIQUE | Filesystem path (TEXT, not BLOB) |
| `album_id` | int FK → albums | NULL = unmatched loose track |
| `title` | text | |
| `track` | int? | Track number |
| `disc` | int? | Disc number |
| `disctitle` | text | |
| `lyrics` | text | |
| `comments` | text | |
| `bpm` | int? | |
| `initial_key` | text? | |
| `length` | float? | Duration in seconds |
| `bitrate` | int? | Read-only from file |
| `bitrate_mode` | text | CBR/VBR/ABR |
| `samplerate` | int? | |
| `bitdepth` | int? | |
| `channels` | int? | |
| `format` | text | MP3, FLAC, etc. |
| `encoder` | text | |
| `mtime` | float | File modification time |
| `added` | float | Import timestamp |

**`albums`** (~22 columns) — one row per release

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `title` | text | |
| `year`, `month`, `day` | int? | Release date |
| `original_year`, `original_month`, `original_day` | int? | Original release date |
| `country` | text | |
| `label` | text | |
| `catalognum` | text | |
| `albumstatus` | text | |
| `albumdisambig` | text | |
| `comp` | bool | Compilation flag |
| `disctotal` | int? | |
| `tracktotal` | int? | |
| `media` | text | Physical media type |
| `script` | text | |
| `language` | text | |
| `barcode` | text | |
| `artpath` | text? | Cover art file path |
| `added` | float | Import timestamp |
| `status` | text | Import state machine state |

### Normalized Relationships

**`artists`** — deduplicated artist entities

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `name` | text | |
| `sort_name` | text | |
| `mb_id` | text? UNIQUE | MusicBrainz artist ID |

**`artist_credits`** — who did what on which album/track

Replaces beets' `artist`, `artists`, `artist_sort`, `artists_sort`, `artist_credit`, `artists_credit`, `albumartist`, `albumartists`, `albumartist_sort`, `albumartists_sort`, `albumartist_credit`, `albumartists_credit`, `composer`, `composer_sort`, `lyricist`, `arranger`, `remixer` columns — all 17+ of them.

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `artist_id` | int FK → artists | |
| `album_id` | int? FK → albums | |
| `track_id` | int? FK → tracks | |
| `role` | text | artist, albumartist, composer, remixer, lyricist, arranger, conductor, producer |
| `credited_name` | text | "Phife Dawg" vs "Malik Taylor" — same artist, different credit |
| `position` | int | Ordering for multi-artist credits |

**`genres`** + junction tables — replaces `\0`-delimited strings

| Table | Columns |
|-------|---------|
| `genres` | `id`, `name` (unique) |
| `album_genres` | `album_id` FK, `genre_id` FK (composite PK) |
| `track_genres` | `track_id` FK, `genre_id` FK (composite PK) |

**`external_ids`** — replaces 15+ `mb_*`/`discogs_*` columns

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `album_id` | int? FK | |
| `track_id` | int? FK | |
| `source` | text | musicbrainz, discogs, acoustid, isrc, asin |
| `kind` | text | release, recording, artist, release_group, work, fingerprint |
| `value` | text | |

New metadata sources need zero schema changes — just new `source`/`kind` values.

**`flex_attrs`** — typed plugin extension fields

| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | |
| `album_id` | int? FK | |
| `track_id` | int? FK | |
| `key` | text | |
| `value` | text | |
| `type` | text | str, int, float, bool, json |

**`replaygain`** — separated loudness metadata

| Column | Type | Notes |
|--------|------|-------|
| `track_id` | int PK FK | |
| `track_gain` | float? | |
| `track_peak` | float? | |
| `album_gain` | float? | |
| `album_peak` | float? | |
| `r128_track_gain` | float? | |
| `r128_album_gain` | float? | |
| `standard` | text | replaygain, r128 |

### Schema Summary

| teebs table | Replaces in beets |
|-------------|-------------------|
| `tracks` (~18 cols) | `items` (92 cols) — track-specific data only |
| `albums` (~22 cols) | `albums` (44 cols) — no per-track info, no artist columns |
| `artists` | 17+ flattened artist columns on items/albums |
| `artist_credits` | Role + ordering for who did what on which release/track |
| `genres` + junctions | `\0`-delimited strings |
| `external_ids` | 15+ `mb_*`/`discogs_*` columns — new sources = zero migration |
| `flex_attrs` | `item_attributes`/`album_attributes` (now typed) |
| `replaygain` | 6 nullable float columns on items |

---

## Pydantic Models (Pipeline Objects)

```python
class ArtistRef(BaseModel):
    name: str
    sort_name: str = ""
    credited_name: str = ""
    role: str = "artist"
    mb_id: str | None = None

class TrackInfo(BaseModel):
    title: str = ""
    artists: list[ArtistRef] = []
    album: str = ""
    year: int | None = None
    track: int | None = None
    disc: int | None = None
    disctitle: str = ""
    genres: list[str] = []
    length: float | None = None
    lyrics: str = ""
    comments: str = ""
    bpm: int | None = None
    initial_key: str | None = None
    external_ids: dict[str, str] = {}

class AlbumInfo(BaseModel):
    title: str = ""
    artists: list[ArtistRef] = []
    year: int | None = None
    month: int | None = None
    day: int | None = None
    original_year: int | None = None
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

ORM models accept validated data via `update_from(info)` and produce it via `to_info()`. Validation and storage are always separate.

---

## Import State Machine

The monolithic beets import is decomposed into independent, resumable steps:

```
added → matching → matched → review → accepted → organizing → done
                 ↘ unmatched → review
```

| State | What happens | CLI command |
|-------|-------------|-------------|
| **added** | Files registered, original tags read and stored | `teebs add` |
| **matching** | Querying metadata sources | `teebs match` |
| **matched/unmatched** | Result ready for review | |
| **review** | Human inspects, edits, accepts/rejects | `teebs review` |
| **accepted** | Metadata confirmed | |
| **organizing** | Writing tags, moving/copying files | `teebs organize` |
| **done** | In the library | |

Or `teebs import` for the full pipeline (for users who want the beets-like experience).

Key design decisions:
- **The queue is a DB table**, not in-memory. Survives across sessions.
- **Each step independently runnable and resumable.** Do 10 of 50 reviews, quit, come back later.
- **Auto-accept threshold** for high-confidence matches. Default: nothing auto-accepts (safe).
- **Sequential execution for v0.1.** Threaded pipeline is a later optimization.

---

## What to Build First (v0.1 Scope)

### Must Have

| Component | Effort | Notes |
|-----------|--------|-------|
| SQLAlchemy ORM + all 10 tables | Medium | Alembic migrations from day one |
| Pydantic TrackInfo/AlbumInfo | Low | Already designed |
| File tag reading | Low | Use `mediafile` |
| `teebs add` — scan files, read tags, store in DB | Medium | First half of import |
| `teebs list` — query and display library | Medium | Simple `field:value` matching |
| CLI framework | Low | `click` |
| Config | Low | Single YAML file |
| `display_artist()` helper | Low | Denormalized display string from normalized artist_credits |

### Should Have

| Component | Effort | Notes |
|-----------|--------|-------|
| `teebs match` — MusicBrainz lookup + LAP matching | High | **Hardest part.** Port beets' autotagger logic. |
| `teebs review` — interactive match review | Medium | Terminal UI for accept/reject/edit |
| `teebs organize` — write tags + move files | Medium | Path templates (`$artist/$album/$track $title`) |
| File organization / path templates | Medium | Simplified version of beets' template system |

### Defer

| Component | Why |
|-----------|-----|
| Plugin system | Build core first, add extensibility when stable |
| All 78 beets plugins | Build only what's needed |
| Multiple metadata sources | MusicBrainz only for v0.1 |
| Threaded import pipeline | Sequential is fine for v0.1 |
| Layered metadata (original/matched/user layers) | Design is clear, implementation can wait |
| Duplicate/variant management | v0.2 |
| Listening history / play counts | v0.2 |
| Undo / operation history | v0.2 |
| Album art table (multiple images) | Single `artpath` for v0.1 |
| Work/recording hierarchy | Keep flat for v0.1 |
| Web UI / API | v0.2+ |
| Beets DB migration tool | v0.2 |

---

## Technology Stack

| Concern | Choice | Rationale |
|---------|--------|-----------|
| Language | Python 3.12+ | Ecosystem, beets compatibility, mediafile |
| Validation | Pydantic v2 | Fast, typed, model_validate from ORM |
| ORM | SQLAlchemy 2.0 | Mapped columns, relationship loading, mature |
| Database | SQLite | Single-file, no server, beets-compatible use case |
| Migrations | Alembic | Never again "add columns, never remove them" |
| Tag I/O | `mediafile` | Extracted from beets, battle-tested, supports all formats |
| CLI | `click` | Standard, simple, replaces beets' custom optparse |
| Config | YAML (PyYAML) or TOML | Single file, no `confuse` dependency |
| Matching | `musicbrainzngs` + scipy (LAP) | Same approach as beets, proven |
| Testing | pytest | Standard |

---

## Key Differences from Beets (Summary)

| Aspect | beets | teebs |
|--------|-------|-------|
| Schema | 2 tables, 136 columns | 10 tables, ~80 columns total |
| Artists | 17+ flattened string columns | Normalized `artists` + `artist_credits` tables |
| External IDs | 15+ hardcoded `mb_*`/`discogs_*` columns | Generic `external_ids` table |
| Genres | `\0`-delimited strings | Junction tables |
| Multi-value fields | Delimiter-separated TEXT columns | Proper relationships |
| Paths | BLOB | TEXT |
| Flex attrs | Untyped (all TEXT) | Typed via `type` column |
| Validation | Mixed into ORM | Separate Pydantic layer |
| Migrations | ALTER TABLE ADD COLUMN, never remove | Alembic |
| Import | Monolithic pipeline | Decomposed state machine |
| Singletons | Special second-class concept | Just an album with one track |
| Foreign keys | None enforced | Real constraints |
| Indices | One (album_id) | On all common query fields |
| Tag writing | Writes many tags, hard to control | Clear minimal set, full control |

---

## Open Questions (Tracked, Not Blocking v0.1)

- **Path template system with normalized artists.** Needs `display_artist(role)` helper — build this in v0.1.
- **Singleton handling.** Tracks with `album_id = NULL`, or auto-create a synthetic album? Start with NULL, see how it feels.
- **Performance with more JOINs.** Verify eager loading (`joinedload`/`selectinload`) keeps things fast. Benchmark early.
- **How opinionated on file layout?** One layout or a small set of choices? Start with one good default.
- **Beets migration path.** Read beets' SQLite DB and import into teebs schema. Not blocking v0.1 but needed for adoption.
- **Tag writing policy.** Which tags get written to files vs stay DB-only? Define a clear, minimal default set.
