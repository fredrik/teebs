# teebs

A research project aimed at building a better data model for [beets](https://beets.io/).

## Requirements

- Python 3.14.3+
- [uv](https://docs.astral.sh/uv/)

## Installation

```sh
uv sync
```

## Usage

```sh
uv run teebs version
```

## Development

Lint, format, and type check:

```sh
uv run ruff check .
uv run ruff format .
uv run ty check
```
