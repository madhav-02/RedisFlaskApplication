import pytest

from app import create_app
from app.cache import get_redis

# Redis has 16 numbered databases. The real app uses 0, so tests use 15.
TEST_REDIS_URL = "redis://localhost:6379/15"


@pytest.fixture
def app():
    return create_app({"TESTING": True, "REDIS_URL": TEST_REDIS_URL})


@pytest.fixture
def client(app):
    """A fake browser that calls the app without starting a real server."""
    return app.test_client()


@pytest.fixture
def redis_client(app):
    """The app's Redis client, with the test database emptied before and after."""
    with app.app_context():
        client = get_redis()
    client.flushdb()
    yield client
    client.flushdb()
