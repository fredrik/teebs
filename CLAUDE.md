# teebs

A research project aimed at building a better data model for beets.

## Stack

- Python 3.14+
- uv for package management
- hatchling for build
- click for CLI

## Layout

```
src/teebs/       # package root
  cli.py         # click-based CLI entry point
```

## Entry point

`teebs.cli:main` — a click group registered as `teebs` console script.

## Linting & formatting

- `uv run ruff check .` — lint
- `uv run ruff format .` — format
- `uv run ty check` — type check

Ruff is configured with a broad rule set (see `ruff.toml`). Line length is 99, double quotes, space indentation. ty enforces unresolved references/imports as errors (see `ty.toml`).

## Secrets and sensitive files

Don't add anything secret or sensitive to `.vscode/settings.json` as that file is committed.
