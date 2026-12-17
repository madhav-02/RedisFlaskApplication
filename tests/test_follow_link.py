import pytest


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


def test_unknown_code_is_not_cached(client, redis_client):
    client.get("/nope123")

    assert redis_client.keys() == []
