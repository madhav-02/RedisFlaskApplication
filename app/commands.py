"""Commands to run in the terminal, like `flask --app app flush-clicks`."""

import signal
import threading

import click
from flask.cli import with_appcontext

from app import links

# with_appcontext lets a command use Redis and Postgres.


@click.command("flush-clicks")
@with_appcontext
def flush_clicks():
    """Move click counts from Redis to Postgres, and update the leaderboard."""
    total = links.flush_clicks()
    click.echo(f"Moved {total} clicks to Postgres.")


@click.command("delete-expired")
@with_appcontext
def delete_expired():
    """Delete links that expired over 30 days ago, with their stats."""
    total = links.delete_expired()
    click.echo(f"Deleted {total} expired links.")


@click.command("worker")
@click.option(
    "--every",
    type=click.IntRange(min=1),
    default=60,
    show_default=True,
    metavar="SECONDS",
    help="Seconds to wait between runs.",
)
@with_appcontext
def worker(every):
    """Keep running, and do both jobs above again and again."""
    # Docker sends SIGTERM to stop a container, and Ctrl+C sends SIGINT. Don't
    # stop right away: finish the current jobs first, so no clicks are lost.
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    click.echo(f"Worker started. Running every {every} seconds.")
    while not stop.is_set():
        run_jobs()
        stop.wait(every)  # Sleeps, but wakes up at once when asked to stop.
    click.echo("Worker stopped.")


def run_jobs():
    """Run every job once. If one fails, log it and still run the others."""
    jobs = [
        ("Clicks moved to Postgres", links.flush_clicks),
        ("Expired links deleted", links.delete_expired),
    ]
    for name, job in jobs:
        try:
            total = job()
            if total:
                click.echo(f"{name}: {total}")
        except Exception as error:
            click.echo(f"{name}: failed, will try again: {error}", err=True)
