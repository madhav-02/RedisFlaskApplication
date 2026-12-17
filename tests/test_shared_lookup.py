"""Many visits to the same uncached link should share one Postgres lookup."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import db, links


@pytest.fixture
def slow_lookups(monkeypatch):
    """Make Postgres lookups slow, and return the list of codes looked up."""
    lookups = []
    real_find_link = db.find_link

    def slow_find_link(code):
        lookups.append(code)
        time.sleep(0.3)  # Long enough for every other visit to arrive.
        return real_find_link(code)

    monkeypatch.setattr(db, "find_link", slow_find_link)
    return lookups


def visit_together(app, paths):
    """Visit all the paths at the same moment."""
    with ThreadPoolExecutor(max_workers=len(paths)) as pool:
        return list(pool.map(lambda path: app.test_client().get(path), paths))


def test_visits_to_one_link_share_a_lookup(app, slow_lookups):
    with app.app_context():
        code = links.create_link("https://example.com")

    responses = visit_together(app, [f"/{code}"] * 30)

    assert {r.headers["Location"] for r in responses} == {"https://example.com"}
    assert slow_lookups == [code]


def test_visits_to_an_unknown_code_share_a_lookup(app, slow_lookups):
    responses = visit_together(app, ["/nope123"] * 30)

    assert {r.status_code for r in responses} == {404}
    assert slow_lookups == ["nope123"]


def test_different_links_are_looked_up_separately(app, slow_lookups):
    with app.app_context():
        first = links.create_link("https://first.com")
        second = links.create_link("https://second.com")

    responses = visit_together(app, [f"/{first}", f"/{second}"])

    locations = [r.headers["Location"] for r in responses]
    assert locations == ["https://first.com", "https://second.com"]
    assert sorted(slow_lookups) == sorted([first, second])


def test_lookup_works_again_after_a_failure(app, monkeypatch):
    with app.app_context():
        code = links.create_link("https://example.com")

        with monkeypatch.context() as patch:
            patch.setattr(db, "find_link", lambda code: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                links.find_url(code)

        assert links.find_url(code) == ("https://example.com", False)
