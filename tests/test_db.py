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


def test_unreachable_postgres_raises_an_error():
    # Nothing listens on port 1, so this acts like Postgres being down.
    app = create_app(
        {"TESTING": True, "DATABASE_URL": "postgresql://x:x@localhost:1/x"}
    )

    with app.app_context():
        with pytest.raises(psycopg.OperationalError):
            with get_connection():
                pass
