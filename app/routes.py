from datetime import datetime, timedelta, timezone

import psycopg
import redis
from flask import Blueprint, current_app, redirect, request

from app import cache, db, links

bp = Blueprint("api", __name__)


@bp.errorhandler(redis.RedisError)
def redis_is_down(error):
    """Answer for routes that can't do their job without Redis."""
    return {"error": "Redis is unavailable, try again soon"}, 503


@bp.errorhandler(psycopg.OperationalError)
def postgres_is_down(error):
    """Answer when Postgres is unreachable, or all its connections are busy."""
    current_app.logger.warning("Postgres failed: %s", error)
    return {"error": "The database is unavailable, try again soon"}, 503


@bp.errorhandler(413)
def request_too_large(error):
    return {"error": "Request is too large"}, 413


@bp.get("/health")
def health():
    """Say whether this server can do its job.

    Load balancers stop sending visitors to a server that answers 503. Links
    still work without Redis, so only a missing Postgres is an error.
    """
    redis_ok = cache.is_healthy()
    postgres_ok = db.is_healthy()
    if not postgres_ok:
        status = "error"
    elif not redis_ok:
        status = "degraded"
    else:
        status = "ok"

    body = {
        "status": status,
        "redis": "ok" if redis_ok else "unreachable",
        "postgres": "ok" if postgres_ok else "unreachable",
    }
    return body, 200 if postgres_ok else 503


@bp.post("/links")
def create_link():
    data = request.get_json(silent=True)  # None if the body is not valid JSON.
    url = data.get("url") if isinstance(data, dict) else None
    if not links.is_valid_url(url):
        return {"error": "Send JSON with a 'url' that starts with http:// or https://"}, 400
    if len(url) > links.MAX_URL_LENGTH:
        return {"error": f"'url' can be at most {links.MAX_URL_LENGTH} characters"}, 400

    expires_at = None
    expires_in = data.get("expires_in")  # Optional. None means "never".
    if expires_in is not None:
        if not links.is_valid_expires_in(expires_in):
            return {"error": "'expires_in' must be whole seconds, up to 10 years"}, 400
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    code = links.create_link(url, expires_at)

    body = {
        "code": code,
        "url": url,
        "short_url": f"{request.host_url}{code}",
        "expires_at": expires_at.isoformat() if expires_at else None,
    }
    return body, 201


@bp.delete("/links/<code>")
def delete_link(code):
    # Codes only have letters and digits, so anything else can't be a link.
    deleted = code.isalnum() and links.delete_link(code)
    if not deleted:
        return {"error": "Link not found"}, 404

    return "", 204  # 204 means "done, and there is nothing to send back".


@bp.get("/links/<code>/stats")
def link_stats(code):
    link = db.find_details(code) if code.isalnum() else None
    if link is None:
        return {"error": "Link not found"}, 404

    expires_at = link["expires_at"]
    return {
        "code": code,
        "url": link["url"],
        # Older clicks are in Postgres, and new ones are still in Redis.
        "clicks": link["clicks"] + cache.get_clicks(code),
        "created_at": link["created_at"].isoformat(),
        "expires_at": expires_at.isoformat() if expires_at else None,
    }


@bp.get("/leaderboard")
def leaderboard():
    top = cache.top_links(10)
    return {"links": [{"code": code, "clicks": clicks} for code, clicks in top]}


@bp.get("/<code>")
def follow_link(code):
    # Codes only have letters and digits, so anything else can't be a link.
    url, from_cache = links.find_url(code) if code.isalnum() else (None, False)
    if url is None:
        return {"error": "Link not found"}, 404

    cache.count_click(code)

    # 302 means "for now", so browsers ask us again on every visit.
    response = redirect(url, code=302)
    response.headers["X-Cache"] = "HIT" if from_cache else "MISS"
    return response
