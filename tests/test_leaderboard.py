from app import cache, db, links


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


def test_flush_restores_a_lost_score(app, client, redis_client):
    code = create(client)
    for _ in range(3):
        client.get(f"/{code}")
    with app.app_context():
        links.flush_clicks()
        redis_client.delete("leaderboard")

        client.get(f"/{code}")
        assert redis_client.zscore("leaderboard", code) == 1

        links.flush_clicks()
    assert redis_client.zscore("leaderboard", code) == 4


def test_flush_does_not_lower_a_score(app, client, redis_client):
    # The score already includes clicks that arrived after the flush began.
    redis_client.zadd("leaderboard", {"abc": 10})

    with app.app_context():
        cache.raise_scores({"abc": 8})

    assert redis_client.zscore("leaderboard", "abc") == 10


def test_flush_does_not_bring_a_deleted_link_back(app, client, redis_client):
    deleted, kept = create(client), create(client)
    client.delete(f"/links/{deleted}")

    with app.app_context():
        cache.raise_scores({deleted: 5, kept: 2})

    assert redis_client.zrange("leaderboard", 0, -1) == [kept]


def test_clicks_are_not_counted_twice_if_updating_scores_fails(
    app, client, redis_client, monkeypatch
):
    code = create(client)
    client.get(f"/{code}")
    monkeypatch.setattr(cache, "raise_scores", lambda totals: 1 / 0)

    with app.app_context():
        try:
            links.flush_clicks()
        except ZeroDivisionError:
            pass
        assert db.find_details(code)["clicks"] == 1
    assert redis_client.get(f"clicks:{code}") is None


def test_flush_keeps_only_the_top_links(app, redis_client, monkeypatch):
    monkeypatch.setattr(cache, "LEADERBOARD_SIZE", 2)
    redis_client.zadd("leaderboard", {"low": 1, "middle": 2, "high": 3})

    with app.app_context():
        links.flush_clicks()

    assert redis_client.zrange("leaderboard", 0, -1) == ["middle", "high"]


def test_slow_but_steady_link_still_reaches_the_leaderboard(
    app, client, redis_client, monkeypatch
):
    monkeypatch.setattr(cache, "LEADERBOARD_SIZE", 1)
    burst, steady = create(client), create(client)
    for _ in range(3):
        client.get(f"/{burst}")

    for _ in range(4):  # One click per flush, so it is trimmed several times.
        client.get(f"/{steady}")
        with app.app_context():
            links.flush_clicks()

    top = client.get("/leaderboard").get_json()["links"]
    assert top == [{"code": steady, "clicks": 4}]
