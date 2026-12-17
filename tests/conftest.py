import pytest

from app import create_app


@pytest.fixture
def client():
    """A fake browser that calls the app without starting a real server."""
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()
