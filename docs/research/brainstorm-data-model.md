# Data Model Brainstorm

Collected annoyances, ideas, and design directions for teebs.

## Core philosophy

- **Albums are the primary unit.** Tracks exist within albums. Not the other
  way around.
- **Opinionated defaults.** One good way to do things, not ten configurable
  ways.
- **Preserve everything.** Original tags, match metadata, provenance — never
  throw information away.

## Annoyances with beets

### Album / item relationship
- Albums and items share many fields but can drift out of sync.
- No clear model for which fields live at album level vs track level.
- Singletons are a weird second-class concept. Teebs may not need them — a
  single track is just an album with one track.

### Metadata sources are baked into the schema
- `mb_albumid`, `mb_trackid`, `discogs_albumid` etc are first-level fields.
- Should be normalized: a separate table linking albums/tracks to external
  source IDs (musicbrainz, discogs, bandcamp, etc).
- Makes adding new sources trivial — no schema migration needed.

### Tag writing
- Beets writes too many tags to files.
- No obvious way to configure which tags are written.
- Not clear what tags are what or how they map to metadata fields.
- **Teebs should have a clear, minimal set of tags it writes**, with full
  control over what goes to file vs what stays in DB only.

### Flexible attributes
- Beets' flexible attributes are confusing. Unclear when to use them vs
  regular fields.
- Teebs needs a cleaner story here. Possibly: fixed schema for core fields,
  plus a well-understood key-value extension mechanism (like JSONB columns or
  a clean EAV table).

### Import workflow
- Almost impossible to edit an import after the fact.
- "Import" conflates: add to library, match metadata, tag files, move files.
  These should be separate steps.
- `import -L` (re-import from library) is a workaround for this conflation.

### Cover art and attachments
- Beets supports exactly one cover image per album. No more, no other file
  types.
- Teebs: N associated files per album/track — covers (front, back, disc),
  booklets, liner notes, cue sheets, logs.

### Genres, moods, descriptors
- Almost entirely missing in beets.
- Should be first-class, multi-valued. An album/track can have multiple
  genres, moods, themes.
- Consider: user-defined tags/labels too ("good for running", "party music").

### MusicBrainz dependency
- Beets is heavily reliant on MB. MB is slow (not beets' fault).
- Teebs should support multiple metadata sources and make "no match / manual"
  a first-class path.

## Feature ideas

### Batching / queue

State machine per album:

```
added → matching → matched → review → accepted → organizing → done
                 ↘ unmatched → review
```

- **added** — files registered, original tags read and stored, nothing else.
- **matching** — actively querying metadata sources.
- **matched/unmatched** — result ready for review.
- **review** — human looking at it (or auto-accepted by confidence threshold).
- **accepted** — metadata confirmed, ready to write tags and move files.
- **organizing** — writing tags, moving files.
- **done** — in the library.

Design principles:
- The queue is a DB table, not in-memory. Survives across sessions.
- **Matching is decoupled from adding.** `teebs add` scans files and stores
  original tags. `teebs match` runs against the queue. Independent steps.
- Auto-accept threshold for high-confidence matches. Default: nothing
  auto-accepts (safe).
- Review is interactive but resumable. Do 10 of 50, quit, come back later.
- Each step independently runnable: `teebs add`, `teebs match`,
  `teebs review`, `teebs organize`. Or `teebs import` for the full pipeline.

Prior art — this "ingest and process are separate concerns" pattern is common:
- **Lidarr/Radarr** — closest analogy. Explicit wanted/queued/downloading/
  imported pipeline with persistent state and auto-accept thresholds.
- **Photo management (Digikam, Lightroom)** — import registers files; tagging,
  face recognition, geotagging happen as separate later passes.
- **Email (mbsync + notmuch)** — fetch, index, read are independent steps.
- **Git** — staging area separates "intend to commit" from "commit."
- Beets is unusual in *not* splitting these phases.

### Source tracking / provenance
- Where did this album come from? (rip, bandcamp, download, friend, etc.)
- First-class field(s), set during import.

### Layered metadata
- Keep original file tags as a layer.
- Keep matched metadata (from MB, discogs, etc) as a layer.
- Keep user overrides as a layer.
- The "effective" metadata is a merge of these layers with clear precedence.
- Enables: undo, re-match, "what did I change?", recreate original files.

### Duplicate / variant management
- Same album from two sources → track both explicitly.
- FLAC + MP3 of the same album → linked as format variants of one logical
  album.

### Relationships
- "This is a remix of that track."
- "This is a remaster of that album."
- "This is a compilation containing tracks from these albums."

### Undo / operation history
- Log of what teebs did and when.
- Ability to reverse operations.

### Listening history
- Play counts, last played, etc. First-class, not bolted on.

## Open questions

- Can we share SQLite with beets during migration, or do we need a separate
  DB that reads beets' DB?
- What is the minimal viable schema to start dogfooding?
- No singletons. Loose tracks go into an "unsorted" album until grouped.
- How opinionated on file layout? One layout, or a small set of choices?
