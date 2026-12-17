from flask import Blueprint

from app import cache

bp = Blueprint("api", __name__)


@bp.get("/health")
def health():
    redis_ok = cache.is_healthy()
    body = {
        "status": "ok" if redis_ok else "error",
        "redis": "ok" if redis_ok else "unreachable",
    }
    return body, 200 if redis_ok else 503
