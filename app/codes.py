"""Makes the random short codes used in links."""

import secrets
import string

ALPHABET = string.ascii_letters + string.digits  # a-z, A-Z and 0-9: 62 characters
CODE_LENGTH = 7


def generate_code():
    """Return a random code, like "aB3xY9z"."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
