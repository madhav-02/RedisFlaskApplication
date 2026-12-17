from flask import Blueprint, redirect, request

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


@bp.delete("/links/<code>")
def delete_link(code):
    # Codes only have letters and digits, so anything else can't be a link.
    deleted = code.isalnum() and links.delete_link(code)
    if not deleted:
        return {"error": "Link not found"}, 404

    return "", 204  # 204 means "done, and there is nothing to send back".


@bp.get("/<code>")
def follow_link(code):
    # Codes only have letters and digits, so anything else can't be a link.
    url, from_cache = links.find_url(code) if code.isalnum() else (None, False)
    if url is None:
        return {"error": "Link not found"}, 404

    # 302 means "for now", so browsers ask us again on every visit.
    response = redirect(url, code=302)
    response.headers["X-Cache"] = "HIT" if from_cache else "MISS"
    return response
