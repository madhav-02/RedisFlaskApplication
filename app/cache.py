"""Everything that talks to Redis lives in this file."""

from datetime import datetime, timezone

import redis
from flask import current_app

LEADERBOARD_KEY = "leaderboard"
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


def save_url(code, url, expires_at=None):
    """Remember the URL for this code.

    Redis deletes it after LINK_TTL seconds, or when the link itself expires if
    that is sooner.
    """
    seconds = LINK_TTL
    if expires_at is not None:
        seconds_left = (expires_at - datetime.now(timezone.utc)).total_seconds()
        seconds = min(seconds, seconds_left)

    # Use milliseconds, so the copy never outlives the link by part of a second.
    milliseconds = int(seconds * 1000)
    if milliseconds > 0:
        try:
            get_redis().set(link_key(code), url, px=milliseconds)
        except redis.RedisError as error:
            current_app.logger.warning("Could not save to the cache: %s", error)


def find_url(code):
    """Return the remembered URL, or None if it is not in the cache.

    If Redis is down, this also returns None, so the caller asks Postgres.
    """
    try:
        return get_redis().get(link_key(code))
    except redis.RedisError as error:
        current_app.logger.warning("Could not read from the cache: %s", error)
        return None


def forget_link(code):
    """Remove everything about this code. Does nothing if it is not there."""
    with get_redis().pipeline() as pipe:
        pipe.delete(link_key(code), clicks_key(code))
        pipe.zrem(LEADERBOARD_KEY, code)
        pipe.execute()


def clicks_key(code):
    """Return the Redis key for a link's click count, like "clicks:aB3xY9z"."""
    return f"clicks:{code}"


def count_click(code):
    """Add 1 to the link's click count and to its leaderboard score.

    INCR reads, adds and saves in one step, so visits at the same moment are
    all counted. A missing counter starts at 0. ZINCRBY does the same for a
    score in a sorted set, which Redis keeps in order from lowest to highest.

    The pipeline sends both commands in one trip and runs them together.

    If Redis is down the click is not counted: opening the link matters more.
    """
    try:
        with get_redis().pipeline() as pipe:
            pipe.incr(clicks_key(code))
            pipe.zincrby(LEADERBOARD_KEY, 1, code)
            pipe.execute()
    except redis.RedisError as error:
        current_app.logger.warning("Could not count a click: %s", error)


def get_clicks(code):
    """Return the number of clicks counted in Redis for this link."""
    return int(get_redis().get(clicks_key(code)) or 0)


def codes_with_clicks():
    """Go through the code of every link that has clicks in Redis.

    SCAN reads the keys in small batches. KEYS would read them all at once and
    make every other request wait.
    """
    for key in get_redis().scan_iter(match=clicks_key("*")):
        yield key.removeprefix(clicks_key(""))


def take_clicks(code):
    """Return the link's click count and remove it from Redis, in one step."""
    return int(get_redis().getdel(clicks_key(code)) or 0)


def put_back_clicks(code, clicks):
    """Return clicks to Redis, adding to any that arrived in the meantime."""
    get_redis().incrby(clicks_key(code), clicks)


def top_links(count):
    """Return (code, clicks) for the most clicked links, highest first."""
    top = get_redis().zrange(
        LEADERBOARD_KEY, 0, count - 1, desc=True, withscores=True
    )
    return [(code, int(score)) for code, score in top]
