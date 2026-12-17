from concurrent.futures import ThreadPoolExecutor

from app import cache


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

    assert redis_client.keys() == []


def test_clicks_at_the_same_moment_are_all_counted(app, redis_client):
    def click(_):
        with app.app_context():
            cache.count_click("abc")

    with ThreadPoolExecutor(max_workers=20) as pool:
        list(pool.map(click, range(500)))

    assert redis_client.get("clicks:abc") == "500"
