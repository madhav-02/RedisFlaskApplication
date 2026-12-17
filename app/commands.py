"""Commands to run in the terminal, like `flask --app app flush-clicks`."""

import click
from flask.cli import with_appcontext

from app import links


@click.command("flush-clicks")
@with_appcontext  # Lets the command use Redis and Postgres.
def flush_clicks():
    """Move click counts from Redis to Postgres."""
    total = links.flush_clicks()
    click.echo(f"Moved {total} clicks to Postgres.")
