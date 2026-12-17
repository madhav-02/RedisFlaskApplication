def create(client):
    return client.post("/links", json={"url": "https://example.com"}).get_json()["code"]


def test_visits_add_to_the_leaderboard_score(client, redis_client):
    code = create(client)
    client.get(f"/{code}")
    client.get(f"/{code}")

    assert redis_client.zscore("leaderboard", code) == 2


def test_deleted_link_leaves_the_leaderboard(client, redis_client):
    code = create(client)
    client.get(f"/{code}")

    client.delete(f"/links/{code}")

    assert redis_client.zscore("leaderboard", code) is None
