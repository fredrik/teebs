# teebs

A music library manager successor to beets. Opinionated, non-destructive, multi-source.

## Stack

- Python >=3.14.3
- uv for package management
- hatchling for build
- click for CLI
- SQLAlchemy 2.0 + SQLite for storage
- Alembic for migrations
- Pydantic v2 for validation
- mediafile for tag I/O
- jellyfish + lap + numpy for matcherger
- musicbrainzngs for MusicBrainz API
- ruff for linting and formatting
- ty for type checking
- pytest for testing

## Layout

```
src/teebs/
  __init__.py
  cli.py              # click CLI: add, list, info, match, review, version
  models.py            # Pydantic models: TrackInfo, AlbumInfo, ArtistRef, display_artist()
  config.py            # Config loading from YAML
  scan.py              # Directory scanning and tag reading via mediafile
  add.py               # Import workflow: scan, copy, create DB rows
  query.py             # Query engine with field:value filtering
  fmt.py               # CLI output formatting
  matching.py          # Match orchestration: MB search -> matcherger -> source layer
  merge.py             # Merge engine: source values -> merged view
  review.py            # Pending change review workflow
  db/
    __init__.py        # Database class (engine, session, init)
    orm.py             # All ORM models (merged view + source layer)
    migrations/        # Alembic migrations
  matcher/
    __init__.py        # Public API: tag_album, AlbumMatch, Recommendation
    distance.py        # Distance accumulator, string_dist, track/album_distance
    match.py           # LAP assignment, recommendation, tag_album
    weights.py         # Default weights and MatchConfig
  sources/
    __init__.py        # MetadataSource protocol
    musicbrainz.py     # MusicBrainz API client
```

## Entry point

`teebs.cli:main` — a click group registered as `teebs` console script.

## Commands

- `teebs add <path>` — scan directory, copy files to library, extract tags into DB
- `teebs list [query...]` — list albums; `-t` for tracks; supports `field:value` filters
- `teebs info <entity>` — detailed view; `album:1`, `track:3`, or just `1` (defaults to album)
- `teebs match [query...]` — match albums against MusicBrainz; `--auto-accept` threshold
- `teebs review` — interactive accept/reject of pending changes; `--accept-all` / `--reject-all`
- `teebs version` — show the installed version

## Database schema

### Merged view (7 tables — Phase 1)

- `albums` — one row per release
- `tracks` — one row per audio file, FK to album
- `artists` — deduplicated artist entities
- `artist_credits` — who did what on which album/track
- `genres`, `album_genres`, `track_genres` — normalized genre junction
- `external_ids` — generic source/kind/value

### Source layer (4 tables — Phase 3)

- `sources` — registry of metadata sources with priority
- `source_values` — per-field, per-source values with confidence
- `source_matches` — entity-level match identifications
- `pending_changes` — changes awaiting review

### MB entities (4 tables — Phase 3)

- `release_groups`, `recordings`, `works`, `recording_works`

## Development

```sh
uv run ruff check .    # lint
uv run ruff format .   # format
uv run ty check        # type check
uv run pytest tests/   # test (56 tests)
```

Ruff is configured with a broad rule set (see `ruff.toml`). Line length is 99, double quotes, space indentation. ty enforces unresolved references/imports as errors (see `ty.toml`).

## Secrets and sensitive files

Don't add anything secret or sensitive to `.vscode/settings.json` as that file is committed.
