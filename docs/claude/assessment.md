# teebs assessment

Claude's assessment of the project, updated after Phase 3 completion.

## Current state

All three planned phases are implemented. The system can:
- Import music from directories (scan, copy, read tags)
- Query the library (albums, tracks, with field:value filters)
- Match against MusicBrainz (autotagger, LAP solver, confidence scoring)
- Store multi-source metadata (source layer with per-field provenance)
- Merge sources by priority into a unified view
- Review pending changes (interactive or bulk accept/reject)

56 tests passing. Lint and type checks clean.

## What works well

**The decomposed pipeline is a real UX win.** add/match/review are independent, resumable steps. You can add 50 albums, walk away, come back to review later. This was the core insight from the design docs and it's working.

**The source layer design is clean.** Per-field, per-source values with confidence and priority-based merge. The schema is queryable with plain SQL. Adding a new source requires zero schema changes.

**The autotagger is solid for a port.** Distance accumulator, LAP solver, and recommendation thresholds match beets' proven approach. String distance has semantic adjustments (articles, feat., parentheticals).

## What needs real-world testing

**Autotagger weights are untested with real data.** The defaults are beets' values, but we haven't validated that the port produces the same results. A test fixture comparing teebs vs beets output on the same input would be valuable.

**Merge engine is simple.** Priority-based scalar merge works. But artist merging (highest-priority source wins entirely) is a punt — it doesn't reconcile artist credits from multiple sources. Good enough for now, will need thought when Discogs or other sources arrive.

**MB API client is thin.** It searches and parses releases, but doesn't handle edge cases like rate limiting backoff, release group dedup, or multi-disc release matching. These will surface with heavier use.

## What's missing for daily use

1. **Tag writing** — the library DB has good metadata but files still have original tags
2. **File organization** — no renaming/moving by path template yet
3. **`teebs import`** — no single command for the full pipeline
4. **No background re-polling** — sources don't update automatically
5. **No beets migration** — can't import an existing beets library

## Risk update

| Risk | Status |
|------|--------|
| Autotagger port is subtly wrong | **Open** — needs real-world validation |
| Merge recomputation is slow | **Low risk** — merge is per-entity, not full-table |
| Structured field merging | **Punted** — highest-priority-wins for artists |
| Schema changes needed | **Managed** — Alembic in place, already used for Phase 3 migration |
| mediafile edge cases | **Low risk** — working for FLAC, needs more format testing |
