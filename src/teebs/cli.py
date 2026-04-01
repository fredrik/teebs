from importlib.metadata import version as pkg_version
from pathlib import Path

import click

from teebs.add import add_directory
from teebs.config import Config, load_config
from teebs.db import Database
from teebs.fmt import (
    format_album_detail,
    format_album_line,
    format_track_detail,
    format_track_line,
)
from teebs.models import display_artist
from teebs.query import get_album_by_id, get_track_by_id, query_albums, query_tracks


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


@main.command("list")
@click.option("-t", "--tracks", is_flag=True, help="List tracks instead of albums.")
@click.argument("query", nargs=-1)
@click.pass_context
def list_cmd(ctx, tracks, query):
    """List albums or tracks. Optionally filter with field:value queries.

    Examples:

      teebs list

      teebs list artist:radiohead

      teebs list year:1997 genre:rock

      teebs list -t artist:blake
    """
    config = _get_config(ctx)
    db = _get_db(config)
    query_str = " ".join(query) if query else None

    with db.session() as session:
        if tracks:
            results = query_tracks(session, query_str)
            if not results:
                click.echo("No tracks found.")
                return
            click.echo(f"{len(results)} track(s):")
            for track in results:
                click.echo(format_track_line(track, show_album=True))
        else:
            results = query_albums(session, query_str)
            if not results:
                click.echo("No albums found.")
                return
            click.echo(f"{len(results)} album(s):")
            for album in results:
                click.echo(format_album_line(album))


@main.command()
@click.argument("entity", type=str)
@click.pass_context
def info(ctx, entity):
    """Show detailed info for an album or track.

    Use 'album:ID' or 'track:ID' to specify. Plain number defaults to album.

    Examples:

      teebs info 1

      teebs info album:1

      teebs info track:3
    """
    config = _get_config(ctx)
    db = _get_db(config)

    entity_type, entity_id = _parse_entity_ref(entity)

    with db.session() as session:
        if entity_type == "track":
            track = get_track_by_id(session, entity_id)
            if track is None:
                click.echo(f"Track #{entity_id} not found.")
                return
            click.echo(format_track_detail(track))
        else:
            album = get_album_by_id(session, entity_id)
            if album is None:
                click.echo(f"Album #{entity_id} not found.")
                return
            click.echo(format_album_detail(album))


def _parse_entity_ref(ref: str) -> tuple[str, int]:
    """Parse 'album:1', 'track:3', or just '1' (defaults to album)."""
    if ":" in ref:
        entity_type, _, id_str = ref.partition(":")
        entity_type = entity_type.lower()
        if entity_type not in ("album", "track"):
            msg = f"Unknown entity type '{entity_type}'. Use 'album' or 'track'."
            raise click.BadParameter(msg)
        return entity_type, int(id_str)
    return "album", int(ref)
