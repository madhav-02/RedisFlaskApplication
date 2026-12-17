import pytest

from app.db import get_connection


def count_links(app):
    with app.app_context():
        with get_connection() as conn:
            return conn.execute("SELECT count(*) FROM links").fetchone()[0]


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


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        123,
        "example.com",
        "https://",
        "ftp://example.com",
        "javascript:alert(1)",
        "https://example.com/a b",
        "https://example.com/\n",
        "https://example.com/\x00",
        "http://[broken",
    ],
)
def test_bad_url_is_rejected(app, client, url):
    response = client.post("/links", json={"url": url})

    assert response.status_code == 400
    assert "error" in response.get_json()
    assert count_links(app) == 0


@pytest.mark.parametrize("body", ["", "not json", "{}", "[]", '"text"'])
def test_bad_body_is_rejected(app, client, body):
    response = client.post("/links", data=body, content_type="application/json")

    assert response.status_code == 400
    assert "error" in response.get_json()
    assert count_links(app) == 0


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "HTTPS://Example.com",
        "http://localhost:8000/page?a=1&b=2#top",
    ],
)
def test_good_url_is_accepted(client, url):
    response = client.post("/links", json={"url": url})

    assert response.status_code == 201
    assert response.get_json()["url"] == url
