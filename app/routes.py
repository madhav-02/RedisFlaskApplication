from flask import Blueprint

from app import cache, db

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
