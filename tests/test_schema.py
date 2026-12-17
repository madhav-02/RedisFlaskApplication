from pathlib import Path

import psycopg
import pytest

import app as app_package
from app.db import get_connection

SCHEMA = (Path(app_package.__file__).parent / "schema.sql").read_text()


@pytest.fixture
def conn(app):
    """A connection with a new links table. Everything is undone after the test."""
    with app.app_context():
        with get_connection() as conn:
            conn.execute("DROP TABLE IF EXISTS links")
            conn.execute(SCHEMA)
            yield conn
            conn.rollback()


def test_new_link_gets_default_values(conn):
    conn.execute("INSERT INTO links (code, url) VALUES ('abc', 'https://example.com')")

    clicks, created_at, expires_at = conn.execute(
        "SELECT clicks, created_at, expires_at FROM links WHERE code = 'abc'"
    ).fetchone()

    assert clicks == 0
    assert created_at.tzinfo is not None
    assert expires_at is None


def test_running_the_schema_again_keeps_existing_links(conn):
    conn.execute("INSERT INTO links (code, url) VALUES ('abc', 'https://example.com')")

    conn.execute(SCHEMA)

    assert conn.execute("SELECT code FROM links").fetchall() == [("abc",)]


def test_two_links_cannot_share_a_code(conn):
    conn.execute("INSERT INTO links (code, url) VALUES ('abc', 'https://example.com')")

    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute("INSERT INTO links (code, url) VALUES ('abc', 'https://other.com')")


def test_a_link_must_have_a_url(conn):
    with pytest.raises(psycopg.errors.NotNullViolation):
        conn.execute("INSERT INTO links (code) VALUES ('abc')")
