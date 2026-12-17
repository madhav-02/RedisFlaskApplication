"""The steps for working with links, built from the smaller pieces."""

from psycopg.errors import UniqueViolation

from app import db
from app.codes import generate_code

MAX_ATTEMPTS = 5


def create_link(url):
    """Save the URL under a new random code, and return the code.

    If the code is already taken, try again with another one.
    """
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        try:
            db.save_link(code, url)
            return code
        except UniqueViolation:
            continue

    raise RuntimeError(f"No free code found after {MAX_ATTEMPTS} attempts")
