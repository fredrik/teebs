# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Workspace Is

This is a **research and design workspace** for building **teebs**, a music library manager successor to [beets](https://github.com/beetbox/beets). The beets source code is included as reference, but the primary work happens in the analysis documents and design files.

## Beets Architecture (Reference)

The analysis in `minimal-core-blind.md` identifies 6 layers:

1. **Database Layer** (`beets/dbcore/`) — SQLite abstraction with fixed + flexible schema, query system, type system
2. **Data Models** (`beets/library/`) — `Item` (92 fields), `Album` (44 fields), `Library` (DB handle)
3. **Import Pipeline** (`beets/importer/`) — staged generator pipeline (can run threaded)
4. **Autotagger** (`beets/autotag/`) — LAP-based track matching, distance scoring. **This is the hardest part to replicate.**
5. **Plugin System** (`beets/plugins.py`) — event bus, 78 bundled plugins
6. **CLI** (`beets/ui/`) — custom optparse-based subcommand framework

## Beets Schema Pain Points (Why Teebs Exists)

- **Massive denormalization** — album metadata copied into every item row (33 fields via `item_keys`)
- **No Artist entity** — 17+ artist-related string columns instead of a normalized table
- **Multi-value fields stored as delimiter-separated strings** (`\0` for artists/genres, `"; "` for albumtypes)
- **Paths stored as BLOBs** — preserves non-UTF-8 bytes but makes DB hard to query
- **No foreign key constraints** — orphans possible
- **Columns never removed** — schema only grows via `ALTER TABLE ADD COLUMN`
- **Flex attrs are untyped** — all stored as TEXT regardless of actual type
- **No indices on common query fields** — all text searches are full table scans

## Open Design Questions

From `teebs-data-model-v0.md` and `plans/brainstorm-data-model.md`:

- Path template system with normalized artists — needs a `display_artist()` helper
- Singleton handling — tracks with `album_id = NULL`, or just albums with one track?
- Album art — single `artpath` or a table for multiple images (front, back, booklet)?
- Work/recording abstraction — model MusicBrainz's work→recording→track hierarchy, or keep flat?
- Performance — more JOINs than beets; need to verify eager loading keeps things fast
- Layered metadata — original tags vs matched metadata vs user overrides as separate layers
- Duplicate/variant management — FLAC + MP3 of same album as linked format variants
- Import as separate steps — add to library, match metadata, tag files, move files should be decomposed
