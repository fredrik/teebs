from importlib.metadata import version as pkg_version

import click


@click.group()
def main():
    """teebs - a better data model for beets."""


@main.command()
def version():
    """Show the version."""
    click.echo(pkg_version("teebs"))
