"""Everything that talks to Redis lives in this file."""

import redis
from flask import current_app

LINK_TTL = 60 * 60  # Seconds to keep a link in the cache: 1 hour.


def init_app(app):
    """Create one Redis client and share it across the whole app.

    This does not connect yet. The client connects when the first command runs,
    and keeps a pool of open connections that later requests reuse.
    """
    app.extensions["redis"] = redis.Redis.from_url(
        app.config["REDIS_URL"],
        decode_responses=True,  # Return str instead of bytes.
        socket_connect_timeout=1,  # Give up quickly if Redis is unreachable.
        socket_timeout=1,
    )


def get_redis():
    """Return the current app's Redis client."""
    return current_app.extensions["redis"]


def is_healthy():
    """Return True if Redis answers a PING."""
    try:
        return get_redis().ping()
    except redis.RedisError:
        return False


def link_key(code):
    """Return the Redis key for a link, like "link:aB3xY9z"."""
    return f"link:{code}"


def save_url(code, url):
    """Remember the URL for this code. Redis deletes it after LINK_TTL seconds."""
    get_redis().set(link_key(code), url, ex=LINK_TTL)


def find_url(code):
    """Return the remembered URL, or None if it is not in the cache."""
    return get_redis().get(link_key(code))


def forget_url(code):
    """Remove this code from the cache. Does nothing if it is not there."""
    get_redis().delete(link_key(code))
