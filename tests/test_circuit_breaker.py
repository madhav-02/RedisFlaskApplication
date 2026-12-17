"""After Redis fails, the app should skip it for a while instead of waiting."""

import socket
import time

import pytest
import redis

from app import cache, create_app, db


@pytest.fixture
def hanging_app(app):
    """An app whose Redis accepts connections but never answers."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        hanging_app = create_app({"REDIS_URL": f"redis://127.0.0.1:{port}/0"})
        yield hanging_app
        hanging_app.extensions["db_pool"].close()


def seconds_to_visit(app, code):
    start = time.monotonic()
    assert app.test_client().get(f"/{code}").status_code == 302
    return time.monotonic() - start


def test_only_the_first_visit_waits_for_a_hanging_redis(hanging_app):
    with hanging_app.app_context():
        code = "abc1234"
        db.save_link(code, "https://example.com")

    assert seconds_to_visit(hanging_app, code) < 1.5  # One wait of 1 second, not 3.
    assert seconds_to_visit(hanging_app, code) < 0.3


def test_redis_is_skipped_and_then_used_again(app, client, redis_client):
    code = client.post("/links", json={"url": "https://example.com"}).get_json()["code"]
    breaker = app.extensions["redis_breaker"]
    breaker.seconds = 0.3

    breaker.record_failure()
    client.get(f"/{code}")
    assert redis_client.keys() == []

    time.sleep(0.4)
    client.get(f"/{code}")
    assert client.get(f"/{code}").headers["X-Cache"] == "HIT"


def test_only_one_call_tests_whether_redis_is_back(app):
    breaker = app.extensions["redis_breaker"]
    breaker.seconds = 0.2
    breaker.record_failure()
    assert not breaker.allows_call()

    time.sleep(0.3)

    assert [breaker.allows_call() for _ in range(3)] == [True, False, False]


def test_delete_clears_the_cache_even_while_redis_is_skipped(app, client, redis_client):
    code = client.post("/links", json={"url": "https://example.com"}).get_json()["code"]
    client.get(f"/{code}")
    app.extensions["redis_breaker"].record_failure()

    assert client.delete(f"/links/{code}").status_code == 204
    assert redis_client.get(f"link:{code}") is None


def test_a_refused_command_does_not_stop_redis_use(app):
    # Redis answered, so it is working. Only the command was wrong.
    with app.app_context():
        with pytest.raises(redis.ResponseError):
            with cache.use_redis() as client:
                client.execute_command("NOT-A-COMMAND")

    assert app.extensions["redis_breaker"].allows_call()
