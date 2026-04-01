# teebs v1 — Vision & First Implementation

A music library manager that succeeds beets. This document consolidates all
research, design, and annoyances into a single plan for the first working
version.

---

## Why teebs exists

Beets is the best music library manager available. It is also frustrating in
ways that compound over time:

**The data model is flat and fragile.** 92 columns on `items`, 44 on `albums`,
33 of which are duplicated between both tables. Albums and items drift out of
sync. "Artist" is not an entity — it's 17+ string columns. Genres are
delimiter-separated strings. External IDs (`mb_albumid`, `discogs_albumid`,
etc.) are baked into the schema as first-class columns, so adding a new source
requires a migration. Columns are never removed. The schema only grows.

**Import is a one-shot, all-or-nothing operation.** It conflates scanning files,
matching metadata, choosing a match, writing tags, and moving files into a
single interactive pipeline. Getting it wrong means `import -L` hacks. Import
decisions aren't tracked. There's no queue, no batching, no "come back later."

**Metadata is lossy.** Original tags are overwritten. Matched metadata isn't
stored separately from what's written to files. There's no way to see what
changed, undo a match, or recreate original files. No audit log of any kind.

**The source/library boundary doesn't exist.** Beets can move files on import,
destroying the source. `fetchart` modifies files in the source directory.
There's no guarantee that your original collection survives an import.

**Plugins are inconsistent and sprawling.** 78 plugins, many stale, no shared
conventions (no universal `--dry-run`, no consistent error handling). The plugin
ecosystem encourages breadth over quality.

**Genre, mood, and descriptive metadata are afterthoughts.** Almost entirely
missing from core. Bolted on via `lastgenre` and flexible attributes.

**MusicBrainz is the only real path.** Other sources exist as plugins but the
architecture assumes MB. MB is slow and not every release is there.

**Tag writing is opaque.** Too many tags written by default. No clear mapping
between DB fields and file tags. Poor error feedback when things don't match up.
No obvious way to control what gets written.

---

## Design principles

### 1. Albums are the primary unit

Tracks exist within albums. A single track is an album with one track. There
are no singletons.

### 2. Copy on import, source is sacred

Import **always copies** from source to library. There is no "move on import."
Source directories are read-only — teebs never modifies, renames, or deletes
anything in the source path. Library files are freely managed: tagged, renamed,
organized.

### 3. Preserve everything

Original file tags are read and stored as a layer. Matched metadata from
MusicBrainz, Discogs, etc. is stored as a separate layer. User overrides are a
third layer. The effective metadata is a computed merge with clear precedence:

```
user override > matched metadata > original tags
```

This enables: undo, re-match, "what changed?", recreate-from-source.

### 4. Proper normalization

Artists are entities. Genres are entities. External IDs are a generic table.
No delimiter-separated strings. No denormalized album fields on tracks. Adding
a new metadata source requires zero schema changes.

### 5. Pydantic for validation, SQLAlchemy for storage

Two separate layers. Pydantic models (`TrackInfo`, `AlbumInfo`) are the
pipeline lingua franca — every stage validates through them. ORM models are
just persistence. The database is queryable with plain SQL by any tool.

### 6. Import is decomposed

Scanning, matching, reviewing, and organizing are independent steps with
persistent state. You can add 50 albums to a queue, walk away, come back
tomorrow to review matches.

### 7. Opinionated defaults

One good way to do things. Not ten configurable ways. Fewer features, done
well. Plugins (if any) follow shared conventions.

### 8. Everything is logged

Every operation is recorded: what happened, when, to what, by whom (user vs
auto-match vs plugin). Import decisions are tracked and queryable.

---

## Architecture

### Layers

```
CLI (click)
  │
  ▼
Pipeline (add → match → review → organize)
  │
  ▼
Pydantic models (TrackInfo, AlbumInfo) ← validation layer
  │
  ▼
SQLAlchemy ORM ← persistence layer
  │
  ▼
SQLite (with Alembic migrations)
```

### Technology choices

| Concern | Choice | Replaces in beets |
|---|---|---|
| CLI | `click` | Custom optparse subcommand parser |
| ORM | SQLAlchemy | Hand-rolled `dbcore` SQLite abstraction |
| Validation | Pydantic | Implicit in model `_fields` dicts |
| Tag I/O | `mediafile` | Same (extracted from beets) |
| Migrations | Alembic | `ALTER TABLE ADD COLUMN`, never remove |
| Config | Single YAML file | `confuse` library |
| Metadata | MusicBrainz (primary) | MusicBrainz (only real path) |
| Python | 3.12+ | 3.8+ |
| Packaging | `uv` | pip/setuptools |

---

## Data model

### Pydantic models (validation + pipeline)

These flow through the entire import and editing pipeline. Every stage
validates through them.

```python
class ArtistRef(BaseModel):
    name: str
    sort_name: str = ""
    credited_name: str = ""
    role: str = "artist"  # artist, albumartist, composer, remixer, ...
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
    original_year: int | None = None
    country: str = ""
    label: str = ""
    catalognum: str = ""
    media: str = ""
    genres: list[str] = []
    albumtypes: list[str] = []
    external_ids: dict[str, str] = {}
```

### ORM models (storage)

10 tables replace beets' 2 flat tables (92+44 columns):

| Table | Rows represent | Replaces in beets |
|---|---|---|
| `tracks` (~18 cols) | Audio files | `items` (92 cols) |
| `albums` (~22 cols) | Releases | `albums` (44 cols) |
| `artists` | Deduplicated people/groups | 17+ flattened string columns |
| `artist_credits` | Who did what on which release/track | Same 17+ columns |
| `genres` | Deduplicated genre names | `\0`-delimited strings |
| `album_genres` | Album ↔ genre junction | Same |
| `track_genres` | Track ↔ genre junction | Same |
| `external_ids` | MusicBrainz, Discogs, ISRC, etc. | 15+ `mb_*`/`discogs_*` columns |
| `flex_attrs` | Plugin custom fields (typed) | Untyped `*_attributes` tables |
| `replaygain` | Loudness metadata | 6 nullable floats on items |

Key design details:

- **`tracks`** — Track-specific data only: title, track/disc number, lyrics,
  bpm, key, length, audio properties (bitrate, samplerate, format, etc.),
  housekeeping (mtime, added). FK to `albums`. Path stored as TEXT, not BLOB.

- **`albums`** — Release-level data only: title, date, country, label,
  catalognum, media, artpath, added. No per-track info, no artist columns.

- **`artists`** — Deduplicated: name, sort_name, mb_id. One row per
  person/group. Linked to albums and tracks via `artist_credits`.

- **`artist_credits`** — role (artist, albumartist, composer, remixer, ...),
  credited_name (allows "Phife Dawg" on one album and "Malik Taylor" on
  another pointing to the same artist), position (preserves ordering).

- **`external_ids`** — source ("musicbrainz", "discogs", "isrc"), kind
  ("release", "recording", "artist", "fingerprint"), value. New metadata
  sources need zero schema changes.

- **`flex_attrs`** — key/value with a `type` column (str, int, float, bool,
  json). Plugins store typed data, not everything-as-TEXT.

- **`replaygain`** — Separated concern: track_gain, track_peak, album_gain,
  album_peak, r128 variants, standard.

Access patterns use `track.album.year` instead of denormalized copies.
Eager loading (`joinedload` / `selectinload`) keeps common operations fast.

### Additional tables for v1

Beyond the data model v0, these are needed to support the decomposed import
pipeline and core tenets:

**`import_queue`** — Persistent import state machine:

```
added → matching → matched → review → accepted → organizing → done
                 ↘ unmatched → review
```

Each album-in-progress is a row. Survives across sessions.

**`metadata_layers`** — Stores the three metadata layers per album/track:
original tags, matched metadata, user overrides. The "effective" metadata is
computed from these layers.

**`events`** — Audit log. Every operation: what, when, to what. Import
decisions, match choices, metadata edits, file operations.

---

## Import pipeline

The central workflow, decomposed into independent steps:

### `teebs add <path>`

Scan files. Copy to library. Read original tags and store as the "original"
metadata layer. Register albums in the import queue with state `added`.
No matching, no tag writing.

### `teebs match`

Run queued albums (state `added`) against metadata sources. Store candidates
and distances. Move to `matched` or `unmatched`. Can be slow — runs in
background, resumes across sessions.

Auto-accept threshold for high-confidence matches. Default: nothing
auto-accepts (safe).

### `teebs review`

Interactive. Show matches, let user accept/reject/override. Store the chosen
match as the "matched" metadata layer, plus any user overrides as the
"override" layer. Resumable — do 10 of 50, quit, come back later.

### `teebs organize`

Compute effective metadata from layers. Write tags to library files. Rename
and move library files per path templates. Move to `done`.

### `teebs import <path>`

Convenience shortcut for the full pipeline: add → match → review → organize.
For users who want the beets-like interactive flow.

---

## Tag writing

Teebs maintains a clear, explicit mapping between DB fields and file tags.

**Principles:**
- Only write tags that are explicitly configured (whitelist, not blacklist).
- The mapping is documented and queryable: "which DB field writes to which
  tag in which format?"
- `--dry-run` on every write operation, always.
- Clear error messages when a tag can't be written (unsupported format, etc.).

---

## What to build (v1 scope)

In priority order:

| Component | Effort | Notes |
|---|---|---|
| SQLAlchemy models + Alembic | Medium | The 10-table schema above |
| Pydantic validation models | Low | Already designed |
| File tag reading via `mediafile` | Low | Read-only initially |
| CLI framework (`click`) | Low | `add`, `match`, `review`, `organize`, `list`, `info` |
| Import: `add` (scan + copy + store original tags) | Medium | The foundation |
| Import: `match` (MusicBrainz only) | High | LAP matching, distance scoring — hardest part |
| Import: `review` (interactive accept/reject) | Medium | TUI, resumable |
| Import: `organize` (write tags + move files) | Medium | Path templates, tag writing |
| Query system (`field:value` matching) | Medium | Simple initially |
| Event/audit log | Low | Append-only table, log everything |
| Config (single YAML) | Low | Minimal config surface |

### What to skip for v1

| Skip | Why |
|---|---|
| Discogs, Spotify, Deezer sources | MusicBrainz first. Others later. |
| Plugin system | No plugins in v1. Build capabilities directly. |
| Web UI / API | CLI only. |
| Media server integration | Out of scope. |
| Transcode / convert | Out of scope. |
| ReplayGain calculation | Store the data if it exists; don't calculate. |
| Smart playlists | Later. |
| Fetchart / embedart | Copy art from source if present. No fetching. |
| Duplicate/variant management | Design later. |
| Album relationships (remix of, remaster of) | Design later. |
| Listening history / play counts | Design later. |
| Regular re-polling of sources | Design for it (metadata layers make it possible), build later. |

---

## Decisions made (formerly open questions)

| Question | Decision | Rationale |
|---|---|---|
| Singletons? | No. An album with one track. | Singletons are a weird second-class concept in beets. One model. |
| Album art? | `artpath` on albums for v1. Multiple-attachment table later. | Keep v1 simple. The annoyance is real but not blocking. |
| Source files modified? | Never. Copy on import. Source is read-only. | Core tenet. Beets' `move` and `fetchart` source-dir writes are a category of bug. |
| Tag writing? | Whitelist. Explicit mapping. `--dry-run` always available. | Beets writes too many tags with no visibility. |
| Work/recording abstraction? | Flat for v1. External IDs capture MB hierarchy. | Can be modeled later if needed. `external_ids` with kind="work" gets us most of the way. |
| Path templates? | `$albumartist/$album/$track $title` with `display_artist()` helper. | Normalized artists need a denormalized display string for paths. |
| Metadata sources? | MusicBrainz only for v1. Architecture supports adding more. | `external_ids` table is source-agnostic by design. |
| Plugin system? | None for v1. Build what's needed directly. | Beets' plugin sprawl is a problem. Fewer things, done well. |
| Layered metadata? | Yes, from day one. Three layers: original, matched, override. | This is what makes "preserve everything" real. Retrofitting is hard. |

---

## Remaining open questions

These can be resolved during implementation:

- **Metadata layer storage.** One table with a `layer` column? Separate tables
  per layer? JSON snapshots per album? The "three layers" concept is decided;
  the storage format is not.
- **Path template syntax.** Reuse beets' `$field` / `%func{}` syntax, or
  simplify? How much template power is actually needed?
- **Performance with JOINs.** The normalized schema means more JOINs than
  beets. Need to verify eager loading keeps things fast on libraries of
  10k+ albums. Test early.
- **Config surface.** What's configurable? Library path, path template,
  auto-accept threshold, tag write whitelist — what else? Keep it minimal.
- **How `display_artist()` works.** Concatenation rules for multi-artist
  credits (join phrases, ordering). Needed for path templates and display.
- **Beets migration path.** Can we import a beets database? How much of the
  92-column schema maps cleanly to the normalized model?
