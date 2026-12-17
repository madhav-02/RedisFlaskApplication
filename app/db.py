"""Everything that talks to Postgres lives in this file."""

import atexit

import psycopg
from flask import current_app
from psycopg_pool import ConnectionPool


def init_app(app):
    """Create one pool of Postgres connections and share it across the app.

    Like the Redis client, this does not connect until a connection is needed.
    """
    pool = ConnectionPool(
        app.config["DATABASE_URL"],
        min_size=0,  # Open connections only when they are needed.
        max_size=5,
        timeout=2,  # Seconds to wait for a connection before giving up.
        check=ConnectionPool.check_connection,  # Replace connections that died.
        open=True,
    )
    atexit.register(pool.close)
    app.extensions["db_pool"] = pool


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
