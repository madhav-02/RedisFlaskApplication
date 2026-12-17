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


def test_leaderboard_is_empty_at_first(client):
    response = client.get("/leaderboard")

    assert response.status_code == 200
    assert response.get_json() == {"links": []}


def test_leaderboard_shows_most_clicked_first(client):
    quiet, popular = create(client), create(client)
    client.get(f"/{quiet}")
    for _ in range(3):
        client.get(f"/{popular}")

    assert client.get("/leaderboard").get_json() == {
        "links": [{"code": popular, "clicks": 3}, {"code": quiet, "clicks": 1}]
    }


def test_leaderboard_shows_only_the_top_ten(client, redis_client):
    redis_client.zadd("leaderboard", {f"code{n}": n for n in range(1, 13)})

    links = client.get("/leaderboard").get_json()["links"]

    assert [link["clicks"] for link in links] == list(range(12, 2, -1))


def test_moving_clicks_to_postgres_keeps_the_leaderboard(app, client):
    code = create(client)
    client.get(f"/{code}")

    app.test_cli_runner().invoke(args=["flush-clicks"])

    links = client.get("/leaderboard").get_json()["links"]
    assert links == [{"code": code, "clicks": 1}]
