from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import cache, db, links


def create(client):
    return client.post("/links", json={"url": "https://example.com"}).get_json()["code"]


def test_every_visit_is_counted(client, redis_client):
    code = create(client)

    for _ in range(3):  # One cache miss, then two hits.
        client.get(f"/{code}")

    assert redis_client.get(f"clicks:{code}") == "3"


def test_click_counts_never_expire(client, redis_client):
    code = create(client)
    client.get(f"/{code}")

    assert redis_client.ttl(f"clicks:{code}") == -1  # -1 means no expiry.


def test_unknown_codes_are_not_counted(client, redis_client):
    client.get("/nope123")
    client.get("/nope123")

    assert redis_client.get("clicks:nope123") is None
    assert redis_client.zcard("leaderboard") == 0


def test_clicks_at_the_same_moment_are_all_counted(app, redis_client):
    def click(_):
        with app.app_context():
            cache.count_click("abc")

    with ThreadPoolExecutor(max_workers=20) as pool:
        list(pool.map(click, range(500)))

    assert redis_client.get("clicks:abc") == "500"


def test_flush_moves_clicks_to_postgres(app, redis_client):
    with app.app_context():
        db.save_link("abc", "https://example.com")
        db.save_link("xyz", "https://example.com")
        redis_client.mset({"clicks:abc": 5, "clicks:xyz": 2})

        assert links.flush_clicks() == 7
        redis_client.set("clicks:abc", 1)
        assert links.flush_clicks() == 1  # Adds to the 5 saved before.

        assert db.find_details("abc")["clicks"] == 6
        assert db.find_details("xyz")["clicks"] == 2
    assert redis_client.keys() == []


def test_flush_with_nothing_to_move(app):
    with app.app_context():
        assert links.flush_clicks() == 0


def test_flush_keeps_clicks_if_postgres_fails(app, redis_client):
    redis_client.set("clicks:abc", 5)
    app.extensions["db_pool"].close()

    with app.app_context():
        with pytest.raises(psycopg.OperationalError):
            links.flush_clicks()

    assert redis_client.get("clicks:abc") == "5"


def test_flush_clicks_command(app, client):
    code = create(client)
    client.get(f"/{code}")

    result = app.test_cli_runner().invoke(args=["flush-clicks"])

    assert result.exit_code == 0
    assert result.output == "Moved 1 clicks to Postgres.\n"
    with app.app_context():
        assert db.find_details(code)["clicks"] == 1
