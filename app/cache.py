"""Everything that talks to Redis lives in this file."""

import atexit
from contextlib import contextmanager
from datetime import datetime, timezone
from itertools import batched

import redis
from flask import current_app

from app.circuit_breaker import CircuitBreaker
from app.click_buffer import ClickBuffer

LEADERBOARD_KEY = "leaderboard"
LEADERBOARD_SIZE = 1000  # Links to keep. More than we show, so there are spares.
LINK_TTL = 60 * 60  # Seconds to keep a link in the cache: 1 hour.
DELETED_TTL = 60  # Seconds to remember that a link was deleted.
MISSING_TTL = 60  # Seconds to remember that a code does not exist.
MISSING = ""  # Saved in place of a URL for codes that do not exist.
CLICK_BATCH_SIZE = 500  # Links per script run. Redis does nothing else meanwhile.
SKIP_SECONDS = 5  # Seconds to skip Redis after it fails.

# A visit can overlap with a delete: it finds the link, the link is deleted, and
# then the visit saves its data and brings the link back. These scripts save
# nothing if the link was just deleted. Redis runs a script as one step, so a
# delete can't slip in between the check and the save.
SAVE_URL_SCRIPT = """
if redis.call('EXISTS', KEYS[1]) == 0 then
    redis.call('SET', KEYS[2], ARGV[1], 'PX', ARGV[2])
end
"""
# GT only raises a score. It may already include clicks newer than the total.
RAISE_SCORES_SCRIPT = """
for i = 1, #ARGV, 2 do
    local code, total = ARGV[i], ARGV[i + 1]
    if redis.call('EXISTS', KEYS[(i + 1) / 2 + 1]) == 0 then
        redis.call('ZADD', KEYS[1], 'GT', total, code)
    end
end
"""
COUNT_CLICKS_SCRIPT = """
for i = 1, #ARGV, 2 do
    local code, clicks = ARGV[i], ARGV[i + 1]
    local deleted_key, clicks_key = KEYS[i + 1], KEYS[i + 2]
    if redis.call('EXISTS', deleted_key) == 0 then
        redis.call('INCRBY', clicks_key, clicks)
        redis.call('ZINCRBY', KEYS[1], clicks, code)
    end
end
"""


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
    app.extensions["redis_breaker"] = CircuitBreaker(SKIP_SECONDS)

    def save(clicks):
        with app.app_context():  # The buffer saves outside of any request.
            save_clicks(clicks)

    buffer = ClickBuffer(app.config["CLICK_BUFFER_SECONDS"], save)
    atexit.register(buffer.flush)  # Save the last clicks when the server stops.
    app.extensions["click_buffer"] = buffer


def get_redis():
    """Return the current app's Redis client."""
    return current_app.extensions["redis"]


class RedisSkipped(redis.ConnectionError):
    """Redis failed a moment ago, so this call was not even tried."""


@contextmanager
def use_redis(always_try=False):
    """Give the Redis client to a `with` block, unless Redis failed recently.

    Without this, every request would wait for a timeout while Redis hangs.
    """
    breaker = current_app.extensions["redis_breaker"]
    if not always_try and not breaker.allows_call():
        raise RedisSkipped("Redis failed recently")

    try:
        yield get_redis()
    except redis.MaxConnectionsError:
        raise  # We are too busy ourselves. Redis did not fail.
    except (redis.ConnectionError, redis.TimeoutError):
        breaker.record_failure()
        raise
    breaker.record_success()


def log_failure(action, error):
    """Log a problem, but not once for every skipped call."""
    if not isinstance(error, RedisSkipped):
        current_app.logger.warning("Could not %s: %s", action, error)


def is_healthy():
    """Return True if Redis answers a PING."""
    try:
        with use_redis() as client:
            return client.ping()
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
            with use_redis() as client:
                save = client.register_script(SAVE_URL_SCRIPT)
                save(keys=[deleted_key(code), link_key(code)], args=[url, milliseconds])
        except redis.RedisError as error:
            log_failure("save to the cache", error)


def find_url(code):
    """Return the remembered URL, or None if it is not in the cache.

    Returns MISSING if we remember that there is no such link.
    If Redis is down, this also returns None, so the caller asks Postgres.
    """
    try:
        with use_redis() as client:
            return client.get(link_key(code))
    except redis.RedisError as error:
        log_failure("read from the cache", error)
        return None


def save_missing(code):
    """Remember for a short time that this code does not exist."""
    try:
        with use_redis() as client:
            # nx: never replace a real URL that was saved in the meantime.
            client.set(link_key(code), MISSING, ex=MISSING_TTL, nx=True)
    except redis.RedisError as error:
        log_failure("save to the cache", error)


def forget_missing(code):
    """Forget that this code did not exist, because now it does."""
    try:
        with use_redis() as client:
            client.delete(link_key(code))
    except redis.RedisError as error:
        log_failure("clear the cache", error)


def deleted_key(code):
    """Return the Redis key that marks a link as just deleted."""
    return f"deleted:{code}"


def forget_links(codes):
    """Remove everything about these codes, and mark them as deleted for a minute.

    The pipeline sends all commands in one trip and runs them together.

    This always tries Redis, because skipping it would leave an old copy behind.
    """
    with use_redis(always_try=True) as client, client.pipeline() as pipe:
        for code in codes:
            pipe.set(deleted_key(code), 1, ex=DELETED_TTL)
            pipe.delete(link_key(code), clicks_key(code))
            pipe.zrem(LEADERBOARD_KEY, code)
        pipe.execute()


def clicks_key(code):
    """Return the Redis key for a link's click count, like "clicks:aB3xY9z"."""
    return f"clicks:{code}"


def count_click(code):
    """Count a click. It reaches Redis within a second, together with others.

    Sending every click on its own would double the trips to Redis. The price is
    that a crash loses up to a second of clicks.
    """
    current_app.extensions["click_buffer"].add(code)


def save_clicks(clicks):
    """Add {code: clicks} to the click counts and the leaderboard scores.

    INCRBY reads, adds and saves in one step, so several servers can add to the
    same count safely. ZINCRBY does the same for a score in a sorted set, which
    Redis keeps in order from lowest to highest.

    If Redis is down these clicks are not counted: opening links matters more.
    """
    for batch in batched(clicks.items(), CLICK_BATCH_SIZE):
        keys = [LEADERBOARD_KEY]
        args = []
        for code, count in batch:
            keys += [deleted_key(code), clicks_key(code)]
            args += [code, count]
        try:
            with use_redis() as client:
                client.register_script(COUNT_CLICKS_SCRIPT)(keys=keys, args=args)
        except redis.RedisError as error:
            log_failure("count clicks", error)


def get_clicks(code):
    """Return the number of clicks counted in Redis for this link."""
    with use_redis() as client:
        return int(client.get(clicks_key(code)) or 0)


def codes_with_clicks():
    """Go through the code of every link that has clicks in Redis.

    SCAN reads the keys in small batches. KEYS would read them all at once and
    make every other request wait.
    """
    with use_redis() as client:
        for key in client.scan_iter(match=clicks_key("*"), count=1000):
            yield key.removeprefix(clicks_key(""))


def take_clicks(codes):
    """Remove these links' click counts from Redis, and return {code: clicks}.

    GETDEL reads and removes a count in one step, so a click that arrives right
    after it starts a new count. The pipeline sends them all in one trip.
    """
    with use_redis() as client, client.pipeline() as pipe:
        for code in codes:
            pipe.getdel(clicks_key(code))
        counts = pipe.execute()
    # SCAN may return a key twice. The second time, its count is already gone.
    return {code: int(count) for code, count in zip(codes, counts) if count}


def put_back_clicks(clicks):
    """Return {code: clicks} to Redis, adding to any that arrived since."""
    with use_redis(always_try=True) as client, client.pipeline() as pipe:
        for code, count in clicks.items():
            pipe.incrby(clicks_key(code), count)
        pipe.execute()


def top_links(count):
    """Return (code, clicks) for the most clicked links, highest first."""
    with use_redis() as client:
        top = client.zrange(LEADERBOARD_KEY, 0, count - 1, desc=True, withscores=True)
    return [(code, int(score)) for code, score in top]


def raise_scores(totals):
    """Raise leaderboard scores to the real totals, given as {code: total}.

    This repairs scores that are too low because the link was trimmed from the
    leaderboard, or because Redis lost some data.
    """
    keys = [LEADERBOARD_KEY]
    args = []
    for code, total in totals.items():
        keys.append(deleted_key(code))
        args += [code, total]
    with use_redis() as client:
        client.register_script(RAISE_SCORES_SCRIPT)(keys=keys, args=args)


def trim_leaderboard():
    """Keep only the links with the most clicks, so the leaderboard stays small."""
    with use_redis() as client:
        # Ranks go from the lowest score (0) to the highest (-1).
        client.zremrangebyrank(LEADERBOARD_KEY, 0, -LEADERBOARD_SIZE - 1)
