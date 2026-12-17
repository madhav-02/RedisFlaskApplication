from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app import db, links


@pytest.fixture(autouse=True)
def app_context(app):
    with app.app_context():
        yield


def save_expired(code, days):
    """Save a link that expired this many days ago."""
    expired = datetime.now(timezone.utc) - timedelta(days=days)
    db.save_link(code, "https://example.com", expired)


def test_only_links_that_expired_over_30_days_ago_are_deleted():
    save_expired("day31", 31)
    save_expired("day29", 29)
    save_expired("future", -1)
    db.save_link("forever", "https://example.com")

    assert links.delete_expired() == 1

    assert db.find_details("day31") is None
    for code in ("day29", "future", "forever"):
        assert db.find_details(code) is not None


def test_many_links_are_deleted_in_batches(monkeypatch):
    monkeypatch.setattr(links, "DELETE_BATCH_SIZE", 2)
    for number in range(5):
        save_expired(f"old{number}", 31)

    assert links.delete_expired() == 5
    assert links.delete_expired() == 0


def test_deleted_links_leave_redis_too(redis_client):
    save_expired("old", 31)
    redis_client.zadd("leaderboard", {"old": 5, "other": 3})
    redis_client.set("clicks:old", 1)

    links.delete_expired()

    assert redis_client.zrange("leaderboard", 0, -1) == ["other"]
    assert redis_client.get("clicks:old") is None


def test_links_are_deleted_next_time_if_postgres_fails(monkeypatch):
    save_expired("old", 31)

    def fail(codes):
        raise psycopg.OperationalError("Postgres went away")

    with monkeypatch.context() as patch:
        patch.setattr(db, "delete_links", fail)
        with pytest.raises(psycopg.OperationalError):
            links.delete_expired()

    assert links.delete_expired() == 1


def test_delete_expired_command(app):
    save_expired("old", 31)

    result = app.test_cli_runner().invoke(args=["delete-expired"])

    assert result.output == "Deleted 1 expired links.\n"
