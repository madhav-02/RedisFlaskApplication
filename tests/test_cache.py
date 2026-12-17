import time
from datetime import datetime, timedelta, timezone

from app import cache


def test_tests_use_their_own_database(redis_client):
    assert redis_client.connection_pool.connection_kwargs["db"] == 15


def test_set_then_get_returns_the_value(redis_client):
    redis_client.set("greeting", "hello")

    assert redis_client.get("greeting") == "hello"


def test_missing_key_returns_none(redis_client):
    assert redis_client.get("does-not-exist") is None


def test_saved_url_can_be_found(app, redis_client):
    with app.app_context():
        cache.save_url("abc", "https://example.com")

        assert cache.find_url("abc") == "https://example.com"


def test_url_is_saved_under_a_link_key(app, redis_client):
    with app.app_context():
        cache.save_url("abc", "https://example.com")

    assert redis_client.keys() == ["link:abc"]


def test_url_that_was_never_saved_is_none(app, redis_client):
    with app.app_context():
        assert cache.find_url("abc") is None


def test_saved_url_expires_after_an_hour(app, redis_client):
    with app.app_context():
        cache.save_url("abc", "https://example.com")

    # TTL is the number of seconds left. Allow a few for a slow computer.
    assert 3590 <= redis_client.ttl("link:abc") <= 3600


def test_expired_url_is_gone(app, redis_client, monkeypatch):
    monkeypatch.setattr(cache, "LINK_TTL", 1)

    with app.app_context():
        cache.save_url("abc", "https://example.com")
        time.sleep(1.1)

        assert cache.find_url("abc") is None


def test_redis_only_evicts_keys_that_have_an_expiry(redis_client):
    settings = redis_client.config_get("maxmemory*")

    assert settings["maxmemory"] == str(100 * 1024 * 1024)
    assert settings["maxmemory-policy"] == "volatile-lru"


def test_cache_uses_the_shorter_of_one_hour_and_the_link_expiry(app, redis_client):
    now = datetime.now(timezone.utc)

    with app.app_context():
        cache.save_url("soon", "https://example.com", now + timedelta(minutes=1))
        cache.save_url("later", "https://example.com", now + timedelta(days=1))
        cache.save_url("past", "https://example.com", now - timedelta(seconds=1))

    assert 50 <= redis_client.ttl("link:soon") <= 60
    assert 3590 <= redis_client.ttl("link:later") <= 3600
    assert not redis_client.exists("link:past")
