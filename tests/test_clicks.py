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
    assert redis_client.keys("clicks:*") == []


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


@pytest.fixture
def small_batches(monkeypatch):
    """Flush 2 links at a time, and return the list of batches saved."""
    monkeypatch.setattr(links, "FLUSH_BATCH_SIZE", 2)
    batches = []
    real_add_clicks = db.add_clicks

    def recording_add_clicks(clicks):
        batches.append(clicks)
        return real_add_clicks(clicks)

    monkeypatch.setattr(db, "add_clicks", recording_add_clicks)
    return batches


def test_flush_saves_several_links_at_once(app, redis_client, small_batches):
    codes = ["a", "b", "c", "d", "e"]
    with app.app_context():
        for number, code in enumerate(codes, start=1):
            db.save_link(code, "https://example.com")
            redis_client.set(f"clicks:{code}", number)

        assert links.flush_clicks() == 15

        saved = [db.find_details(code)["clicks"] for code in codes]
    assert saved == [1, 2, 3, 4, 5]
    assert [len(batch) for batch in small_batches] == [2, 2, 1]


def test_failed_batch_goes_back_and_saved_batches_stay(
    app, redis_client, small_batches, monkeypatch
):
    codes = ["a", "b", "c", "d"]
    with app.app_context():
        for code in codes:
            db.save_link(code, "https://example.com")
            redis_client.set(f"clicks:{code}", 1)

        save_batch = db.add_clicks

        def fail_on_second_batch(clicks):
            if small_batches:
                raise psycopg.OperationalError("Postgres went away")
            return save_batch(clicks)

        monkeypatch.setattr(db, "add_clicks", fail_on_second_batch)
        with pytest.raises(psycopg.OperationalError):
            links.flush_clicks()

        in_postgres = sum(db.find_details(code)["clicks"] for code in codes)
    assert in_postgres == 2
    assert len(redis_client.keys("clicks:*")) == 2


def test_flush_ignores_clicks_of_deleted_links(app, redis_client):
    redis_client.set("clicks:gone", 5)
    with app.app_context():
        db.save_link("abc", "https://example.com")
        redis_client.set("clicks:abc", 1)

        links.flush_clicks()

        assert db.find_details("abc")["clicks"] == 1
    assert redis_client.keys() == ["leaderboard"]
    assert redis_client.zrange("leaderboard", 0, -1) == ["abc"]


def test_no_clicks_are_lost_while_flushing(app, redis_client):
    with app.app_context():
        db.save_link("abc", "https://example.com")

    def click(number):
        with app.app_context():
            cache.count_click("abc")
            if number % 50 == 0:
                links.flush_clicks()

    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(click, range(500)))

    with app.app_context():
        links.flush_clicks()
        assert db.find_details("abc")["clicks"] == 500
