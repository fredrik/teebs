# teebs implementation plan

Claude's plan for building teebs, based on Fredrik's design notes.

## What's done

### Phase 1: Data model + `teebs add` -- DONE

- 7 merged view tables (albums, tracks, artists, artist_credits, genres + junctions, external_ids)
- Pydantic models (TrackInfo, AlbumInfo, ArtistRef) with display_artist()
- ORM <-> Pydantic via to_info() / update_from()
- Database class, Alembic setup, initial migration
- File scanning + tag reading via mediafile
- `teebs add` — copy files, extract tags, populate DB
- Config via YAML (library_path)

### Phase 2: `teebs list` + `teebs info` -- DONE

- Query engine with field:value filtering (title, artist, year, genre, country, label, format, path)
- `teebs list` — albums or tracks with optional filters
- `teebs info` — detailed view by ID

### Phase 3: MusicBrainz matching + source layer -- DONE

Built in 6 sub-parts:

1. **Source layer tables** — sources, source_values, source_matches, pending_changes + MB entity tables (release_groups, recordings, works, recording_works). Alembic migration.
2. **Autotagger port** — Distance accumulator, string_dist (Levenshtein + semantic adjustments), track_distance (6 dimensions), album_distance (11+ dimensions), LAP assignment, recommendation thresholds.
3. **MusicBrainz API client** — MetadataSource protocol, MusicBrainzSource (search + lookup via musicbrainzngs), artist-credit/medium-list/release parsing.
4. **Merge engine** — Priority-based scalar merge, union for genres, highest-priority-wins for artists. write_source_values, merge_entity.
5. **`teebs match`** — Orchestrates MB search -> autotagger -> source layer writes -> auto-accept or pending changes.
6. **`teebs review`** — Interactive and bulk accept/reject of pending changes. Triggers merge on accept.

---

## What's next

Not planned in detail. Build when needed.

- **Tag writing + file organization** (`teebs organize`) — write configured tags back to library files, rename/move by path template
- **`teebs import`** — full pipeline: add + match + review + organize in sequence
- **More metadata sources** — Discogs, Last.fm, etc.
- **Background source re-polling** — periodic MB re-checks
- **Path templates** — configurable file layout
- **Plugin system** — not needed yet
- **Beets DB migration tool** — needed for adoption

## Open questions

- **Structured field merging.** Currently highest-priority source wins for artists. Multi-source artist credit reconciliation needs real thought.
- **Path template syntax.** Decide when `teebs organize` is built.
- **Pending change grouping.** Currently one change per field. Grouping per entity would be better UX.
- **Album art.** Single `artpath` column. Multiple images table later.
- **Autotagger accuracy.** Weights are beets' defaults. May need tuning with real-world data.

## Principles

1. **Opinionated.** One good way.
2. **Non-destructive.** Never modify source files.
3. **Import everything.** No gatekeeping.
4. **Plain SQL.** No nested JSON, no application-specific encoding.
5. **Simple first.** Build the v0 schema, evolve with Alembic.
