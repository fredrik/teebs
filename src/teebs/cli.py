from importlib.metadata import version as pkg_version
from pathlib import Path

import click

from teebs.add import add_directory
from teebs.config import Config, load_config
from teebs.db import Database
from teebs.models import display_artist


@click.group()
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False, path_type=Path),
    default=None,
    help="Path to config file.",
)
@click.pass_context
def main(ctx, config_path):
    """teebs - a better data model for beets."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path


def _get_config(ctx) -> Config:
    return load_config(ctx.obj.get("config_path"))


def _get_db(config: Config) -> Database:
    config.library_path.mkdir(parents=True, exist_ok=True)
    db = Database(config.effective_db_path())
    db.create_tables()
    return db


@main.command()
def version():
    """Show the version."""
    click.echo(pkg_version("teebs"))


@main.command()
@click.argument("path", type=click.Path(exists=True, path_type=Path))
@click.pass_context
def add(ctx, path):
    """Add music from a directory to the library."""
    config = _get_config(ctx)
    db = _get_db(config)

    with db.session() as session:
        albums = add_directory(session, path, config.library_path)
        session.commit()

        for album in albums:
            artist_str = display_artist(album.to_info().artists) or "Unknown Artist"
            n_tracks = len(album.tracks)
            click.echo(f"Added: {artist_str} - {album.title} ({n_tracks} tracks)")

    click.echo("Done.")
