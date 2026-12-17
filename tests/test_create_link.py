from datetime import datetime, timedelta, timezone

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


def test_link_never_expires_by_default(client):
    response = client.post("/links", json={"url": "https://example.com"})

    assert response.get_json()["expires_at"] is None


def test_expiry_is_returned_and_saved(app, client):
    body = client.post(
        "/links", json={"url": "https://example.com", "expires_in": 3600}
    ).get_json()
    expires_at = datetime.fromisoformat(body["expires_at"])

    time_left = expires_at - datetime.now(timezone.utc)
    assert timedelta(seconds=3590) < time_left <= timedelta(seconds=3600)
    with app.app_context():
        with get_connection() as conn:
            saved = conn.execute("SELECT expires_at FROM links").fetchone()[0]
    assert saved == expires_at


@pytest.mark.parametrize("expires_in", [0, -5, 1.5, "60", True, [], 10**12])
def test_bad_expiry_is_rejected(app, client, expires_in):
    response = client.post(
        "/links", json={"url": "https://example.com", "expires_in": expires_in}
    )

    assert response.status_code == 400
    assert "expires_in" in response.get_json()["error"]
    assert count_links(app) == 0


def test_longest_allowed_url_is_accepted(client):
    url = "https://example.com/".ljust(2048, "a")

    assert client.post("/links", json={"url": url}).status_code == 201


def test_too_long_url_is_rejected(app, client):
    url = "https://example.com/".ljust(2049, "a")

    response = client.post("/links", json={"url": url})

    assert response.status_code == 400
    assert "2048" in response.get_json()["error"]
    assert count_links(app) == 0


def test_huge_request_is_rejected(app, client):
    response = client.post("/links", json={"url": "https://a.com/" + "a" * 1_000_000})

    assert response.status_code == 413
    assert "error" in response.get_json()
    assert count_links(app) == 0
