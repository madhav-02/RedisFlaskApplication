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
