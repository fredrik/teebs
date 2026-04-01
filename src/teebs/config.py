"""Configuration — single YAML file."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

_DEFAULT_CONFIG_PATH = Path("~/.config/teebs/config.yaml").expanduser()


class Config(BaseModel):
    """Top-level teebs configuration."""

    library_path: Path = Path("~/Music/teebs").expanduser()
    db_path: Path | None = None  # defaults to library_path / "teebs.db"

    def effective_db_path(self) -> Path:
        return self.db_path or self.library_path / "teebs.db"


def load_config(path: Path | None = None) -> Config:
    """Load config from YAML file, or return defaults."""
    p = path or _DEFAULT_CONFIG_PATH
    if p.exists():
        data = yaml.safe_load(p.read_text()) or {}
        return Config(**data)
    return Config()
