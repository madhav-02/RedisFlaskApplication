"""What still works when Redis is down."""

import pytest

from app import create_app, links


@pytest.fixture
def broken_app(app):
    """An app that can reach Postgres but not Redis."""
    # Nothing listens on port 1, so this acts like Redis being down.
    broken_app = create_app({"TESTING": True, "REDIS_URL": "redis://localhost:1/0"})
    yield broken_app
    broken_app.extensions["db_pool"].close()


def test_links_are_still_found_in_postgres(broken_app):
    with broken_app.app_context():
        code = links.create_link("https://example.com")

        assert links.find_url(code) == ("https://example.com", False)


def test_redirects_still_work(broken_app):
    client = broken_app.test_client()
    link = client.post("/links", json={"url": "https://example.com"}).get_json()

    response = client.get(f"/{link['code']}")

    assert response.status_code == 302
    assert response.headers["Location"] == "https://example.com"
    assert response.headers["X-Cache"] == "MISS"


def test_routes_that_need_redis_return_503(broken_app):
    client = broken_app.test_client()
    link = client.post("/links", json={"url": "https://example.com"}).get_json()

    stats = client.get(f"/links/{link['code']}/stats")
    leaderboard = client.get("/leaderboard")
    delete = client.delete(f"/links/{link['code']}")

    for response in (stats, leaderboard, delete):
        assert response.status_code == 503
        assert "error" in response.get_json()
