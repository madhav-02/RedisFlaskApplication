import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import cache, create_app, db
from app.click_buffer import ClickBuffer


def test_clicks_are_added_up_and_saved_together():
    saved = []
    buffer = ClickBuffer(0.2, saved.append)

    for code in ["abc", "xyz", "abc"]:
        buffer.add(code)
    assert saved == []

    time.sleep(0.4)
    assert saved == [{"abc": 2, "xyz": 1}]


def test_clicks_after_a_save_start_a_new_batch():
    saved = []
    buffer = ClickBuffer(0.1, saved.append)

    buffer.add("abc")
    time.sleep(0.3)
    buffer.add("abc")
    time.sleep(0.3)

    assert saved == [{"abc": 1}, {"abc": 1}]


def test_flushing_with_no_clicks_saves_nothing():
    saved = []

    ClickBuffer(1, saved.append).flush()

    assert saved == []


def test_no_clicks_are_lost_between_threads():
    saved = []
    buffer = ClickBuffer(0.01, saved.append)

    with ThreadPoolExecutor(max_workers=20) as pool:
        list(pool.map(lambda _: buffer.add("abc"), range(20_000)))
    buffer.flush()
    time.sleep(0.1)

    assert sum(batch["abc"] for batch in saved) == 20_000


@pytest.fixture
def buffered_app(app):
    """An app that collects clicks for a moment, like the real one."""
    buffered_app = create_app({"TESTING": True, "CLICK_BUFFER_SECONDS": 0.3})
    yield buffered_app
    buffered_app.extensions["db_pool"].close()


def test_visits_reach_redis_after_a_moment(buffered_app, redis_client):
    with buffered_app.app_context():
        db.save_link("abc", "https://example.com")
    client = buffered_app.test_client()

    for _ in range(3):
        assert client.get("/abc").status_code == 302
    assert redis_client.get("clicks:abc") is None

    time.sleep(0.6)
    assert redis_client.get("clicks:abc") == "3"
    assert redis_client.zscore("leaderboard", "abc") == 3


def test_collected_clicks_do_not_bring_a_deleted_link_back(buffered_app, redis_client):
    with buffered_app.app_context():
        db.save_link("abc", "https://example.com")
    client = buffered_app.test_client()
    client.get("/abc")

    client.delete("/links/abc")
    time.sleep(0.6)

    assert redis_client.get("clicks:abc") is None
    assert redis_client.zscore("leaderboard", "abc") is None


def test_many_links_are_saved_in_several_batches(app, redis_client, monkeypatch):
    monkeypatch.setattr(cache, "CLICK_BATCH_SIZE", 2)

    with app.app_context():
        cache.save_clicks({f"code{n}": n for n in range(1, 6)})

    assert [redis_client.get(f"clicks:code{n}") for n in range(1, 6)] == list("12345")
    assert redis_client.zcard("leaderboard") == 5
