from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app import links
from app.db import find_link, get_connection, save_link


@pytest.fixture(autouse=True)
def app_context(app):
    """Run every test in this file inside the app, so it can reach Postgres."""
    with app.app_context():
        yield


def all_links():
    with get_connection() as conn:
        return conn.execute("SELECT code, url FROM links").fetchall()


def test_saved_link_is_in_the_database():
    save_link("abc", "https://example.com")

    assert all_links() == [("abc", "https://example.com")]


def test_saving_a_taken_code_fails_and_keeps_the_first_link():
    save_link("abc", "https://first.com")

    with pytest.raises(psycopg.errors.UniqueViolation):
        save_link("abc", "https://second.com")

    assert all_links() == [("abc", "https://first.com")]


def test_sql_inside_a_url_is_saved_as_plain_text():
    url = "https://example.com/'); DROP TABLE links; --"

    save_link("abc", url)

    assert all_links() == [("abc", url)]


def test_create_link_tries_again_when_the_code_is_taken(monkeypatch):
    save_link("taken", "https://first.com")
    # Replace the random generator with one that returns these codes in order.
    codes = iter(["taken", "taken", "free"])
    monkeypatch.setattr(links, "generate_code", lambda: next(codes))

    assert links.create_link("https://second.com") == "free"
    assert sorted(all_links()) == [
        ("free", "https://second.com"),
        ("taken", "https://first.com"),
    ]


def test_create_link_gives_up_if_every_code_is_taken(monkeypatch):
    save_link("taken", "https://first.com")
    monkeypatch.setattr(links, "generate_code", lambda: "taken")

    with pytest.raises(RuntimeError):
        links.create_link("https://second.com")

    assert all_links() == [("taken", "https://first.com")]


def test_find_link_returns_the_matching_url():
    save_link("abc", "https://first.com")
    save_link("xyz", "https://second.com")

    assert find_link("xyz") == ("https://second.com", None)


def test_find_link_returns_none_for_an_unknown_code():
    assert find_link("nope") is None


def test_codes_are_case_sensitive():
    save_link("abc", "https://example.com")

    assert find_link("ABC") is None


def test_link_is_found_only_until_it_expires():
    now = datetime.now(timezone.utc)
    save_link("old", "https://example.com", now - timedelta(seconds=1))
    later = now + timedelta(minutes=1)
    save_link("new", "https://example.com", later)

    assert find_link("old") is None
    assert find_link("new") == ("https://example.com", later)
