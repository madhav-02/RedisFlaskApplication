"""The steps for working with links, built from the smaller pieces."""

from itertools import batched
from urllib.parse import urlsplit

from psycopg.errors import UniqueViolation

from app import cache, db
from app.codes import generate_code
from app.shared_calls import SharedCalls

MAX_ATTEMPTS = 5
MAX_URL_LENGTH = 2048  # Characters. Every cached URL uses Redis memory.
MAX_EXPIRES_IN = 10 * 365 * 24 * 60 * 60  # Seconds in 10 years.
FLUSH_BATCH_SIZE = 500  # Links to move to Postgres at a time.
KEEP_EXPIRED_DAYS = 30  # Expired links don't work, but their stats stay this long.
DELETE_BATCH_SIZE = 500  # Expired links to delete at a time.

lookups = SharedCalls()


def is_valid_url(url):
    """Return True for a web address, like "https://example.com/page"."""
    if not isinstance(url, str):
        return False
    # Real URLs have no spaces, line breaks or other invisible characters.
    if " " in url or not url.isprintable():
        return False
    try:
        parts = urlsplit(url)
    except ValueError:  # Python could not make sense of it.
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def is_valid_expires_in(seconds):
    """Return True for a whole number of seconds, from 1 up to 10 years."""
    # Python counts True as the number 1, so compare the exact type.
    return type(seconds) is int and 1 <= seconds <= MAX_EXPIRES_IN


def create_link(url, expires_at=None):
    """Save the URL under a new random code, and return the code.

    If the code is already taken, try again with another one.
    """
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        try:
            db.save_link(code, url, expires_at)
        except UniqueViolation:
            continue
        cache.forget_missing(code)
        return code

    raise RuntimeError(f"No free code found after {MAX_ATTEMPTS} attempts")


def find_url(code):
    """Return the URL for this code, and whether it came from the cache.

    The URL is None if there is no such link.

    Look in the cache first, and ask Postgres only if it is not there. When a
    popular link leaves the cache, many visits miss it at once. They share one
    Postgres lookup, so they don't overload it.
    """
    url = cache.find_url(code)
    if url == cache.MISSING:
        return None, True
    if url is not None:
        return url, True

    return lookups.run(code, lambda: find_in_postgres(code)), False


def find_in_postgres(code):
    """Return the URL from Postgres, and save the answer for later visits."""
    link = db.find_link(code)
    if link is None:
        cache.save_missing(code)
        return None

    url, expires_at = link
    cache.save_url(code, url, expires_at)
    return url


def delete_link(code):
    """Delete a link everywhere. Return True if it existed in Postgres.

    Postgres goes first. If the cache were cleared first, a visit in between
    could find the link in Postgres and put it straight back in the cache.
    """
    deleted = db.delete_link(code)
    # Clear the cache even if Postgres had no such link, in case an earlier
    # delete stopped halfway and left a copy behind.
    cache.forget_links([code])
    return deleted


def flush_clicks():
    """Move all click counts from Redis to Postgres. Return how many were moved.

    If the program is killed between the two steps, one batch of clicks is lost.
    That is fine for statistics, but would not be for something like payments.
    """
    total = 0
    for codes in batched(cache.codes_with_clicks(), FLUSH_BATCH_SIZE):
        clicks = cache.take_clicks(codes)
        try:
            totals = db.add_clicks(clicks)
        except Exception:
            cache.put_back_clicks(clicks)
            raise
        cache.raise_scores(totals)
        total += sum(clicks.values())
    cache.trim_leaderboard()
    return total


def delete_expired():
    """Delete links that expired over 30 days ago. Return how many.

    Redis goes first here. These links stopped working long ago, so no visit can
    bring them back. If Postgres then fails, the next run finds them again.
    """
    total = 0
    while codes := db.find_long_expired(KEEP_EXPIRED_DAYS, DELETE_BATCH_SIZE):
        cache.forget_links(codes)
        db.delete_links(codes)
        total += len(codes)
    return total
