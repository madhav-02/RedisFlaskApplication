"""What visitors see when Postgres is busy or down."""

from app.db import get_connection


def test_full_pool_returns_503(app, client):
    pool = app.extensions["db_pool"]
    pool.resize(1, 1)
    pool.timeout = 0.1

    with app.app_context():
        with get_connection():  # Keep the only connection busy.
            response = client.get("/nope123")

    assert response.status_code == 503
    assert "error" in response.get_json()


def test_unreachable_postgres_returns_503(app, client):
    app.extensions["db_pool"].close()

    visit = client.get("/nope123")
    create = client.post("/links", json={"url": "https://example.com"})

    for response in (visit, create):
        assert response.status_code == 503
        assert "error" in response.get_json()


def test_cached_links_work_without_postgres(app, client):
    link = client.post("/links", json={"url": "https://example.com"}).get_json()
    client.get(f"/{link['code']}")
    app.extensions["db_pool"].close()

    assert client.get(f"/{link['code']}").status_code == 302
