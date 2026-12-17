import pytest

from app import cache


def create(client, url="https://example.com"):
    return client.post("/links", json={"url": url}).get_json()["code"]


def test_deleted_link_stops_working(client):
    code = create(client)

    response = client.delete(f"/links/{code}")

    assert response.status_code == 204
    assert client.get(f"/{code}").status_code == 404


def test_other_links_are_kept(client):
    deleted = create(client)
    kept = create(client)

    client.delete(f"/links/{deleted}")

    assert client.get(f"/{kept}").status_code == 302


def test_deleting_twice_returns_404(client):
    code = create(client)
    client.delete(f"/links/{code}")

    assert client.delete(f"/links/{code}").status_code == 404


# %00 is an invisible character that Postgres refuses to search for.
@pytest.mark.parametrize("code", ["nope123", "%00"])
def test_deleting_an_unknown_link_returns_404(client, code):
    response = client.delete(f"/links/{code}")

    assert response.status_code == 404
    assert response.get_json() == {"error": "Link not found"}


def test_deleted_link_stops_working_even_if_it_was_cached(client):
    code = create(client)
    client.get(f"/{code}")  # This visit saves the link to the cache.

    client.delete(f"/links/{code}")

    assert client.get(f"/{code}").status_code == 404


def test_delete_clears_a_copy_left_in_the_cache(client, redis_client):
    # The link is gone from Postgres, but an old copy is still in Redis.
    redis_client.set("link:old1234", "https://example.com")

    client.delete("/links/old1234")

    assert redis_client.get("link:old1234") is None


def test_delete_removes_the_click_count(client, redis_client):
    code = create(client)
    client.get(f"/{code}")

    client.delete(f"/links/{code}")

    assert redis_client.get(f"clicks:{code}") is None


def test_visit_during_a_delete_does_not_bring_the_link_back(app, client, redis_client):
    code = create(client)
    client.delete(f"/links/{code}")

    # A visit that found the link just before the delete does these steps after it.
    with app.app_context():
        cache.save_url(code, "https://example.com")
        cache.count_click(code)

    assert client.get(f"/{code}").status_code == 404
    assert client.get("/leaderboard").get_json() == {"links": []}
    assert redis_client.get(f"clicks:{code}") is None


def test_deleted_marker_expires(client, redis_client):
    code = create(client)

    client.delete(f"/links/{code}")

    assert 50 <= redis_client.ttl(f"deleted:{code}") <= 60
