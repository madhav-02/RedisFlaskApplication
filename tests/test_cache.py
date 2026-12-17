def test_tests_use_their_own_database(redis_client):
    assert redis_client.connection_pool.connection_kwargs["db"] == 15


def test_set_then_get_returns_the_value(redis_client):
    redis_client.set("greeting", "hello")

    assert redis_client.get("greeting") == "hello"


def test_missing_key_returns_none(redis_client):
    assert redis_client.get("does-not-exist") is None
