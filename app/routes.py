from flask import Blueprint, request

from app import cache, db
from app.codes import generate_code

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
    url = request.get_json()["url"]
    code = generate_code()
    db.save_link(code, url)

    body = {"code": code, "url": url, "short_url": f"{request.host_url}{code}"}
    return body, 201
