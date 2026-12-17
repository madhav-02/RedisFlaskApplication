from app.db import get_connection


def test_create_link_returns_the_new_link(client):
    response = client.post("/links", json={"url": "https://example.com"})

    assert response.status_code == 201
    body = response.get_json()
    assert len(body["code"]) == 7
    assert body["url"] == "https://example.com"
    assert body["short_url"] == f"http://localhost/{body['code']}"


def test_created_link_is_saved(app, client):
    body = client.post("/links", json={"url": "https://example.com"}).get_json()

    with app.app_context():
        with get_connection() as conn:
            rows = conn.execute("SELECT code, url FROM links").fetchall()

    assert rows == [(body["code"], "https://example.com")]


def test_same_url_twice_gives_two_links(client):
    first = client.post("/links", json={"url": "https://example.com"}).get_json()
    second = client.post("/links", json={"url": "https://example.com"}).get_json()

    assert first["code"] != second["code"]
