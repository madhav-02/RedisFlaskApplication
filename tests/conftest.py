import os

import psycopg
import pytest

from app import create_app
from app.cache import get_redis
from app.db import get_connection

# Redis has 16 numbered databases. The real app uses 0, so tests use 15.
TEST_REDIS_URL = "redis://localhost:6379/15"

# Postgres databases have names. The real app uses "shortener".
POSTGRES_SERVER = "postgresql://shortener:shortener@localhost:5432"
TEST_DATABASE_URL = f"{POSTGRES_SERVER}/shortener_test"

# create_app() reads these, so every app made in a test uses the test databases.
os.environ["REDIS_URL"] = TEST_REDIS_URL
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Create a new, empty test database once, before the first test runs."""
    # We can't drop the database we are connected to, so connect to "postgres",
    # which every Postgres server has. CREATE DATABASE can't run inside a
    # transaction, so autocommit is needed.
    with psycopg.connect(
        f"{POSTGRES_SERVER}/postgres", autocommit=True, connect_timeout=2
    ) as conn:
        conn.execute("DROP DATABASE IF EXISTS shortener_test WITH (FORCE)")
        conn.execute("CREATE DATABASE shortener_test")


@pytest.fixture
def app():
    """A new app, with nothing left over from earlier tests."""
    # Save clicks right away, so tests can check them without waiting.
    app = create_app({"TESTING": True, "CLICK_BUFFER_SECONDS": 0})
    with app.app_context():
        with get_connection() as conn:
            conn.execute("TRUNCATE links")  # Delete every row.
        get_redis().flushdb()  # Delete every key.
    yield app
    # Postgres allows 100 connections, so give them back after each test.
    app.extensions["db_pool"].close()


@pytest.fixture
def client(app):
    """A fake browser that calls the app without starting a real server."""
    return app.test_client()


@pytest.fixture
def redis_client(app):
    """The app's Redis client, for looking at what the app stored."""
    with app.app_context():
        return get_redis()
