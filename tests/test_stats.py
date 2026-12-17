from datetime import datetime, timedelta, timezone

import pytest

from app.db import save_link


def test_stats_of_a_new_link(client):
    link = client.post("/links", json={"url": "https://example.com"}).get_json()

    response = client.get(f"/links/{link['code']}/stats")

    assert response.status_code == 200
    stats = response.get_json()
    assert datetime.fromisoformat(stats.pop("created_at"))
    assert stats == {
        "code": link["code"],
        "url": "https://example.com",
        "clicks": 0,
        "expires_at": None,
    }


def test_stats_count_visits(client):
    link = client.post("/links", json={"url": "https://example.com"}).get_json()
    client.get(f"/{link['code']}")
    client.get(f"/{link['code']}")

    stats = client.get(f"/links/{link['code']}/stats").get_json()

    assert stats["clicks"] == 2


def test_expired_links_still_have_stats(app, client):
    expired = datetime.now(timezone.utc) - timedelta(days=1)
    with app.app_context():
        save_link("old1234", "https://example.com", expired)

    stats = client.get("/links/old1234/stats").get_json()

    assert datetime.fromisoformat(stats["expires_at"]) == expired


# %00 is an invisible character that Postgres refuses to search for.
@pytest.mark.parametrize("code", ["nope123", "%00"])
def test_stats_of_an_unknown_link_returns_404(client, code):
    assert client.get(f"/links/{code}/stats").status_code == 404
