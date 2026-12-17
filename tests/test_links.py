import psycopg
import pytest

from app.db import get_connection, save_link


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
