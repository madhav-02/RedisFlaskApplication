from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import create_app
from app.db import get_connection


def test_tests_use_their_own_database(app):
    with app.app_context():
        with get_connection() as conn:
            row = conn.execute("SELECT current_database()").fetchone()

    assert row == ("shortener_test",)


def test_apps_created_without_config_use_the_test_databases():
    app = create_app()

    assert app.config["DATABASE_URL"].endswith("/shortener_test")
    assert app.config["REDIS_URL"].endswith("/15")


def test_can_run_a_query(app):
    with app.app_context():
        with get_connection() as conn:
            row = conn.execute("SELECT 1 + 1").fetchone()

    assert row == (2,)


def test_startup_creates_a_missing_table(app):
    with app.app_context():
        with get_connection() as conn:
            conn.execute("DROP TABLE links")

        create_app()

        with get_connection() as conn:
            assert conn.execute("SELECT count(*) FROM links").fetchone() == (0,)


def test_restart_keeps_existing_links(app):
    with app.app_context():
        with get_connection() as conn:
            conn.execute("INSERT INTO links (code, url) VALUES ('abc', 'https://a.com')")

        create_app()

        with get_connection() as conn:
            # DELETE ... RETURNING reads the rows and cleans up in one go.
            rows = conn.execute("DELETE FROM links RETURNING code").fetchall()

    assert rows == [("abc",)]


def test_startup_fails_if_postgres_is_unreachable():
    # Nothing listens on port 1, so this acts like Postgres being down.
    with pytest.raises(psycopg.OperationalError):
        create_app(
            {
                "DATABASE_URL": "postgresql://x:x@localhost:1/x",
                "DATABASE_STARTUP_TIMEOUT": 0.5,
            }
        )


def test_servers_can_start_at_the_same_moment(app):
    with app.app_context():
        with get_connection() as conn:
            conn.execute("DROP TABLE links")

    with ThreadPoolExecutor(max_workers=8) as pool:
        apps = list(pool.map(lambda _: create_app(), range(8)))

    for new_app in apps:
        new_app.extensions["db_pool"].close()


def test_pool_size_is_ten_by_default(app):
    assert app.extensions["db_pool"].max_size == 10


def test_pool_size_can_be_changed(monkeypatch):
    monkeypatch.setenv("DATABASE_POOL_SIZE", "3")

    app = create_app()

    assert app.extensions["db_pool"].max_size == 3
    app.extensions["db_pool"].close()
