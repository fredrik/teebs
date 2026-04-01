# teebs — Research Summary

Compacted from the research workspace. See `docs/research/` for full documents.

---

## What teebs is

A music library manager, successor to beets. Same domain (local music collection
management, metadata, organization), fundamentally different data model.

## Design principles

Seven departures from beets:

1. **Import everything, gate nothing.** Every file enters the library unconditionally.
   Confidence scores are metadata *about* metadata, stored per-source — never used
   as an import gate. The files that most need management are the ones with the worst
   metadata.

2. **Import is not overwrite.** Importing means adding a file to the library. Source
   data is stored in separate layers. A wrong match is a low-confidence entry you can
   ignore or delete — nothing irreversible happened.

3. **Sources are layers, not overwrites.** File tags, MusicBrainz, Discogs, user edits
   — all stored separately, all preserved. The library view is a merge of layers
   according to configurable priority rules.

4. **Confidence is recorded, not enforced.** Stored per-source match. Merge rules can
   use confidence, but it never prevents data from being stored.

5. **Background fetch, foreground review.** Source fetching happens in the background.
   Changes appear in a pending queue. Review is separate: human, agent, or automated
   rules.

6. **The library is always queryable.** Both the merged view and individual source
   layers are queryable. Plain SQLite, standard SQL.

7. **Non-destructive by default.** Tag writing, renaming, moving are explicit separate
   actions — never side effects of importing.

## Core philosophy

- **Albums are the primary unit.** Tracks exist within albums. A single track is an
  album with one track (no "singletons" as a special case).
- **Opinionated defaults.** One good way to do things.
- **Preserve everything.** Original tags, match metadata, provenance.

## Import pipeline

Decoupled steps, each independently runnable:

```
added → matching → matched → review → accepted → organizing → done
                 ↘ unmatched → review
```

- `teebs add` — scan files, store original tags. Nothing else.
- `teebs match` — query metadata sources against the queue.
- `teebs review` — human/agent inspects, accepts, rejects, edits. Resumable.
- `teebs organize` — write tags, move files. Explicit opt-in.
- `teebs import` — full pipeline shortcut.

The queue is a DB table (survives across sessions). Auto-accept threshold for
high-confidence matches, default: nothing auto-accepts.

## Data model (v0 — core)

Pydantic for validation, SQLAlchemy for storage. Two separate layers. Pydantic models
(`TrackInfo`, `AlbumInfo`) are the pipeline lingua franca. ORM models are persistence.

### Principles

- Proper normalization — no album fields denormalized onto tracks.
- Real columns, not JSON blobs — queryable with plain SQL.
- Paths as TEXT, not BLOB.

### Tables

| Table | Purpose | Replaces in beets |
|---|---|---|
| `tracks` | Audio files (~18 cols) | `items` (92 cols) |
| `albums` | Releases (~22 cols) | `albums` (44 cols) |
| `artists` | Deduplicated people/groups | 17+ flattened string columns |
| `artist_credits` | Role, credited name, position per album/track | Same 17+ columns |
| `genres` + `album_genres` + `track_genres` | Normalized many-to-many | `\0`-delimited strings |
| `external_ids` | Source + kind + value (MB, Discogs, ISRC, etc.) | 15+ `mb_*`/`discogs_*` columns |
| `flex_attrs` | Plugin custom fields with `type` column | Untyped `_attributes` tables |
| `replaygain` | Loudness metadata, separate table | 6 nullable floats on items |

### Pydantic models

```python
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
    year: int | None = None       # 1000–2999
    track: int | None = None      # >= 0
    disc: int | None = None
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

### Key normalizations

- **Artists as entities.** One `artists` table, linked via `artist_credits` with role
  and position. `credited_name` allows "Phife Dawg" on one album and "Malik Taylor"
  on another, same `ArtistORM` row.
- **External IDs are generic.** `(source, kind, value)` — adding new sources needs
  zero schema changes.
- **Genres are junction tables.** Not delimiter-separated strings.
- **Flex attrs are typed.** `type` column: str, int, float, bool, json.
- **Alembic for migrations.** Not "add columns, never remove them."

## Further ideas (v1, v2)

Explored but not committed to for the initial build.

### v1 additions: entity hierarchy

Three optional lookup tables with nullable FKs from existing tables:

- **ReleaseGroup** — "OK Computer" as a concept, across editions/pressings.
  Enables: "what editions of this album do I own?"
- **Recording** — the audio itself, independent of which album it appears on.
  Enables: "how many copies of Karma Police do I have across albums?"
- **Work** — the composition, self-referential `parent_id` for movements.
  Enables classical music support. Non-classical users pay zero cost.
- **join_phrase on ArtistCredit** — lossless reconstruction of multi-artist display
  strings ("X feat. Y") without parsing heuristics.

All nullable/optional. Populated for free during MusicBrainz autotagging.

### v2 additions: source layer

The core architectural departure — the v1 tables become a **materialized merged view**
computed from an underlying source layer:

- **`sources`** — registry (file_tags, musicbrainz, discogs, user, etc.) with priority.
- **`source_values`** — per-field, per-source values with confidence and timestamp.
- **`source_matches`** — entity-level match identifications per source.
- **`pending_changes`** — queue of source changes awaiting review (human/agent/auto-rules).
- **Merge rules** (config, not DB) — strategy per field: priority, highest_confidence,
  union, longest, newest. Auto-accept/reject thresholds.

## Beets architecture (reference)

Six layers identified via static analysis of beets source:

1. **Database** (`dbcore/`) — hand-rolled SQLite abstraction, fixed + flexible schema,
   query system, type system.
2. **Models** (`library/`) — Item (~92 fields), Album (~44 fields), Library (DB handle).
3. **Import pipeline** (`importer/`) — staged generator pipeline, can run threaded.
4. **Autotagger** (`autotag/`) — LAP-based track matching, distance scoring.
   **This is the hardest part to replicate.**
5. **Plugin system** (`plugins.py`) — event bus, 50+ bundled plugins.
6. **CLI** (`ui/`) — custom optparse subcommand framework.

### Beets pain points driving teebs

- Massive denormalization (album fields copied into every item row)
- No artist entity (17+ string columns)
- Multi-value fields as delimiter-separated strings
- Paths as BLOBs
- No FK constraints, columns never removed
- Flex attrs untyped, no indices on common fields
- Import conflates: add to library + match + tag + move (should be separate steps)
- Confidence as import gate (unmatched = unmanaged)
- Single cover image per album, no other attachments

## Feature ideas (from brainstorm)

- **Cover art and attachments** — N associated files per album/track (front, back, disc,
  booklets, liner notes, cue sheets, logs).
- **Genres, moods, descriptors** — first-class, multi-valued. User-defined tags/labels.
- **Source provenance** — where did this album come from? (rip, bandcamp, download, etc.)
- **Duplicate/variant management** — same album from two sources, FLAC + MP3 as linked
  format variants.
- **Relationships** — remix of, remaster of, compilation containing tracks from.
- **Undo/operation history** — log of what teebs did, ability to reverse.
- **Listening history** — play counts, last played. First-class.

## Open questions

- **Path templates** with normalized artists — needs `display_artist()` helper.
- **Singleton handling** — tracks with `album_id = NULL`, or always in an album?
- **Album art** — single `artpath` or table for multiple images?
- **Performance** — more JOINs than beets. Eager loading strategy needed.
- **Tag writing** — clear, minimal set of tags written to files, full control over
  what goes to file vs DB only.
- **File layout** — one opinionated layout, or a small set of choices?

## Stack

- Python >= 3.14.3
- uv, hatchling, click, ruff, ty
- Pydantic for validation
- SQLAlchemy for storage
- Alembic for migrations
- mediafile (or mutagen) for tag reading/writing
