import pytest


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
