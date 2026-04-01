# teebs

A music library manager successor to [beets](https://beets.io/). Opinionated, non-destructive, multi-source.

## Requirements

- Python 3.14.3+
- [uv](https://docs.astral.sh/uv/)

## Installation

```sh
uv sync
```

## Quick start

```sh
# Add music to the library (copies files, reads tags)
uv run teebs add ~/Music/incoming/

# List albums
uv run teebs list

# Filter by artist, year, genre
uv run teebs list artist:radiohead
uv run teebs list year:1997 genre:rock

# List tracks
uv run teebs list -t artist:blake

# Detailed album info
uv run teebs info 1

# Detailed track info
uv run teebs info track:3

# Match against MusicBrainz
uv run teebs match
uv run teebs match artist:radiohead

# Review pending metadata changes
uv run teebs review
uv run teebs review --accept-all
```

## Design principles

- **Copy on import.** Source files are never modified. Library files are copies.
- **Import everything.** No confidence gate. All files enter the library unconditionally.
- **Sources are layers.** File tags, MusicBrainz, user edits — stored separately. Merged view is computed from sources by priority.
- **Albums are the primary unit.** A single track is an album with one track. No singletons.
- **Proper normalization.** Artists are entities. Genres are entities. External IDs are generic. No delimiter-separated strings.
- **Plain SQL.** The database is queryable by any SQLite tool. No JSON blobs, no application-specific encoding.
- **Decomposed import.** Add, match, review, and organize are independent steps with persistent state.

## Development

```sh
uv run ruff check .    # lint
uv run ruff format .   # format
uv run ty check        # type check
uv run pytest tests/   # test
```
