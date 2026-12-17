"""Everything that talks to Postgres lives in this file."""

import atexit

import psycopg
from flask import current_app
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def init_app(app):
    """Create one pool of Postgres connections, then make sure our table exists."""
    pool = ConnectionPool(
        app.config["DATABASE_URL"],
        min_size=0,  # Open connections only when they are needed.
        max_size=app.config["DATABASE_POOL_SIZE"],
        timeout=2,  # Seconds to wait for a connection before giving up.
        check=ConnectionPool.check_connection,  # Replace connections that died.
        open=True,
    )
    atexit.register(pool.close)
    app.extensions["db_pool"] = pool
    try:
        create_tables(app)
    except Exception:
        pool.close()  # Otherwise it keeps trying to connect in the background.
        raise


def create_tables(app):
    """Run schema.sql, which creates the links table if it is missing.

    If Postgres can't be reached in time, this raises an error and the server
    does not start: without its table the app could not do anything useful.
    """
    with app.open_resource("schema.sql") as file:
        schema = file.read()

    timeout = app.config["DATABASE_STARTUP_TIMEOUT"]
    with app.extensions["db_pool"].connection(timeout=timeout) as conn:
        # Servers that start together would all try to create the table, and all
        # but one would crash. This lock makes them take turns. It is released
        # when the block ends. The number only has to be the same everywhere.
        conn.execute("SELECT pg_advisory_xact_lock(1)")
        conn.execute(schema)


def get_connection():
    """Borrow a connection from the pool. Use it in a `with` block.

    When the block ends, changes are saved and the connection goes back to the
    pool. If the block raises an error, its changes are undone instead.
    """
    return current_app.extensions["db_pool"].connection()


def is_healthy():
    """Return True if Postgres answers a simple query."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False


def save_link(code, url, expires_at=None):
    """Save a new link. Raises UniqueViolation if the code is already taken."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO links (code, url, expires_at) VALUES (%s, %s, %s)",
            (code, url, expires_at),
        )


def find_link(code):
    """Return the URL saved under this code, and when it expires (or None).

    Returns just None if there is no such link, or if it has expired.
    """
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT url, expires_at FROM links
            WHERE code = %s AND (expires_at IS NULL OR expires_at > now())
            """,
            (code,),
        ).fetchone()


def delete_link(code):
    """Delete a link. Return True if it existed, or False if there was none."""
    with get_connection() as conn:
        result = conn.execute("DELETE FROM links WHERE code = %s", (code,))
    return result.rowcount == 1


def find_details(code):
    """Return everything about a link as a dict, or None if there is no such link.

    Unlike find_link, this also finds links that have expired.
    """
    with get_connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        return cursor.execute("SELECT * FROM links WHERE code = %s", (code,)).fetchone()


def add_clicks(clicks):
    """Add {code: clicks} to the saved totals, and return the new {code: total}.

    Links that are gone are ignored.
    unnest turns the two lists into rows, so one statement updates every link.
    """
    with get_connection() as conn:
        rows = conn.execute(
            """
            UPDATE links SET clicks = links.clicks + new.clicks
            FROM unnest(%s::text[], %s::bigint[]) AS new (code, clicks)
            WHERE links.code = new.code
            RETURNING links.code, links.clicks
            """,
            (list(clicks.keys()), list(clicks.values())),
        ).fetchall()
    return dict(rows)


def find_long_expired(days, limit):
    """Return codes of links that expired more than this many days ago."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT code FROM links
            WHERE expires_at < now() - make_interval(days => %s)
            ORDER BY expires_at
            LIMIT %s
            """,
            (days, limit),
        ).fetchall()
    return [code for (code,) in rows]


def delete_links(codes):
    """Delete several links at once."""
    with get_connection() as conn:
        conn.execute("DELETE FROM links WHERE code = ANY(%s)", (codes,))
