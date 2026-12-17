"""Commands to run in the terminal, like `flask --app app flush-clicks`."""

import signal
import threading

import click
from flask.cli import with_appcontext

from app import links


@click.command("flush-clicks")
@click.option(
    "--every",
    type=click.IntRange(min=1),
    metavar="SECONDS",
    help="Keep running, and flush again after this many seconds.",
)
@with_appcontext  # Lets the command use Redis and Postgres.
def flush_clicks(every):
    """Move click counts from Redis to Postgres, and update the leaderboard."""
    if every is None:
        total = links.flush_clicks()
        click.echo(f"Moved {total} clicks to Postgres.")
        return

    # Docker sends SIGTERM to stop a container, and Ctrl+C sends SIGINT. Don't
    # stop right away: finish the current flush first, so no clicks are lost.
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    click.echo(f"Moving clicks to Postgres every {every} seconds.")
    flush_until_stopped(every, stop)
    click.echo("Stopped.")


def flush_until_stopped(seconds, stop):
    """Flush again and again. A failure is logged, and the next flush tries again."""
    while not stop.is_set():
        try:
            total = links.flush_clicks()
            if total:
                click.echo(f"Moved {total} clicks to Postgres.")
        except Exception as error:
            click.echo(f"Could not move clicks, will try again: {error}", err=True)
        stop.wait(seconds)  # Sleeps, but wakes up at once when asked to stop.
