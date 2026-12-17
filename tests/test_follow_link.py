import time

import pytest

from app import db, links


def test_short_link_redirects_to_the_url(client):
    url = "https://example.com/page?a=1&b=2#top"
    code = client.post("/links", json={"url": url}).get_json()["code"]

    response = client.get(f"/{code}")

    assert response.status_code == 302
    assert response.headers["Location"] == url


# %00 is an invisible character that Postgres refuses to search for.
@pytest.mark.parametrize("path", ["/nope123", "/favicon.ico", "/%00"])
def test_unknown_code_returns_404(client, path):
    response = client.get(path)

    assert response.status_code == 404
    assert response.get_json() == {"error": "Link not found"}


def test_health_is_not_treated_as_a_code(client):
    assert client.get("/health").status_code == 200


def test_visiting_a_link_saves_it_to_the_cache(client, redis_client):
    url = "https://example.com"
    code = client.post("/links", json={"url": url}).get_json()["code"]
    assert redis_client.keys() == []  # Creating a link does not cache it.

    client.get(f"/{code}")

    assert redis_client.get(f"link:{code}") == url


def test_unknown_code_is_remembered_for_a_minute(client, redis_client, monkeypatch):
    assert client.get("/nope123").status_code == 404
    assert 50 <= redis_client.ttl("link:nope123") <= 60

    monkeypatch.setattr(db, "find_link", lambda code: pytest.fail("looked up"))
    assert client.get("/nope123").status_code == 404


def test_new_link_works_even_if_its_code_was_unknown_before(client, monkeypatch):
    client.get("/new1234")
    monkeypatch.setattr(links, "generate_code", lambda: "new1234")

    client.post("/links", json={"url": "https://example.com"})

    assert client.get("/new1234").status_code == 302


def test_second_visit_does_not_ask_postgres(client, monkeypatch):
    url = "https://example.com"
    code = client.post("/links", json={"url": url}).get_json()["code"]

    # Count the Postgres lookups, while still doing them for real.
    lookups = []
    real_find_link = db.find_link

    def counting_find_link(code):
        lookups.append(code)
        return real_find_link(code)

    monkeypatch.setattr(db, "find_link", counting_find_link)

    first = client.get(f"/{code}")
    second = client.get(f"/{code}")

    assert first.headers["Location"] == second.headers["Location"] == url
    assert lookups == [code]


def test_x_cache_header_is_miss_then_hit(client):
    body = client.post("/links", json={"url": "https://example.com"}).get_json()

    first = client.get(f"/{body['code']}")
    second = client.get(f"/{body['code']}")

    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"


def test_cached_link_stops_working_when_it_expires(client):
    code = client.post(
        "/links", json={"url": "https://example.com", "expires_in": 1}
    ).get_json()["code"]

    assert client.get(f"/{code}").headers["X-Cache"] == "MISS"
    assert client.get(f"/{code}").headers["X-Cache"] == "HIT"
    time.sleep(1.1)
    assert client.get(f"/{code}").status_code == 404


def test_impossible_codes_are_not_looked_up(client, monkeypatch):
    monkeypatch.setattr(db, "find_link", lambda code: pytest.fail("looked up"))

    assert client.get("/wordpress").status_code == 404
