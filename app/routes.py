from flask import Blueprint, request

from app import cache, db, links

bp = Blueprint("api", __name__)


@bp.get("/health")
def health():
    redis_ok = cache.is_healthy()
    postgres_ok = db.is_healthy()
    all_ok = redis_ok and postgres_ok

    body = {
        "status": "ok" if all_ok else "error",
        "redis": "ok" if redis_ok else "unreachable",
        "postgres": "ok" if postgres_ok else "unreachable",
    }
    return body, 200 if all_ok else 503


@bp.post("/links")
def create_link():
    data = request.get_json(silent=True)  # None if the body is not valid JSON.
    url = data.get("url") if isinstance(data, dict) else None
    if not links.is_valid_url(url):
        return {"error": "Send JSON with a 'url' that starts with http:// or https://"}, 400

    code = links.create_link(url)

    body = {"code": code, "url": url, "short_url": f"{request.host_url}{code}"}
    return body, 201
