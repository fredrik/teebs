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
from teebs.matching import match_album
from teebs.models import display_artist
from teebs.query import get_album_by_id, get_track_by_id, query_albums, query_tracks
from teebs.review import accept_all as do_accept_all
from teebs.review import accept_change, list_pending, reject_change
from teebs.review import reject_all as do_reject_all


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


@main.command()
@click.argument("query", nargs=-1)
@click.option(
    "--auto-accept",
    type=float,
    default=0.04,
    help="Auto-accept threshold (distance). Default: 0.04 (strong matches only).",
)
@click.pass_context
def match(ctx, query, auto_accept):
    """Match albums against MusicBrainz.

    Optionally filter which albums to match with field:value queries.

    Examples:

      teebs match

      teebs match artist:radiohead

      teebs match year:2010
    """

    config = _get_config(ctx)
    db = _get_db(config)
    query_str = " ".join(query) if query else None

    with db.session() as session:
        albums = query_albums(session, query_str)
        if not albums:
            click.echo("No albums to match.")
            return

        click.echo(f"Matching {len(albums)} album(s) against MusicBrainz...")
        for album in albums:
            info = album.to_info()
            artist_str = display_artist(info.artists) or "Unknown Artist"
            click.echo(f"\n  {artist_str} - {album.title}")

            result = match_album(session, album, auto_accept_thresh=auto_accept)
            if result is None:
                click.echo("    No match found.")
            else:
                rec = result.recommendation.value
                click.echo(
                    f"    Best: {result.album.title} (dist={result.distance:.3f}, rec={rec})"
                )
                if result.distance <= auto_accept:
                    click.echo("    Auto-accepted.")
                else:
                    click.echo("    Pending review. Run 'teebs review' to accept/reject.")

            session.commit()

    click.echo("\nDone.")


@main.command()
@click.option("--accept-all", is_flag=True, help="Accept all pending changes.")
@click.option("--reject-all", is_flag=True, help="Reject all pending changes.")
@click.pass_context
def review(ctx, accept_all, reject_all):
    """Review pending metadata changes.

    Without flags, lists all pending changes interactively.
    With --accept-all or --reject-all, bulk-processes all changes.

    Examples:

      teebs review

      teebs review --accept-all
    """

    config = _get_config(ctx)
    db = _get_db(config)

    with db.session() as session:
        if accept_all:
            count = do_accept_all(session)
            session.commit()
            click.echo(f"Accepted {count} change(s).")
            return

        if reject_all:
            count = do_reject_all(session)
            session.commit()
            click.echo(f"Rejected {count} change(s).")
            return

        # Interactive review.
        pending = list_pending(session)
        if not pending:
            click.echo("No pending changes.")
            return

        click.echo(f"{len(pending)} pending change(s):\n")
        for change in pending:
            source_name = change.source.name if change.source else "?"
            click.echo(
                f"  [{change.id}] {change.entity_type}:{change.entity_id} "
                f"{change.field}: {change.old_value!r} -> {change.new_value!r} "
                f"(source={source_name}, conf={change.confidence:.2f})"
            )

            action = click.prompt("    [a]ccept / [r]eject / [s]kip", default="s")
            if action.lower().startswith("a"):
                accept_change(session, change)
                click.echo("    Accepted.")
            elif action.lower().startswith("r"):
                reject_change(session, change)
                click.echo("    Rejected.")
            else:
                click.echo("    Skipped.")

        session.commit()
        click.echo("\nDone.")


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
