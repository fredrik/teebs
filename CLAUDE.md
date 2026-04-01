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
