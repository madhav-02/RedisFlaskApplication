import os

from flask import Flask

from app import cache, db
from app.commands import delete_expired, flush_clicks, worker
from app.routes import bp


def create_app(config=None):
    """Build and return a new Flask app.

    Tests pass `config` to override the default settings.
    """
    app = Flask(__name__)
    app.config["REDIS_URL"] = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    app.config["DATABASE_URL"] = os.environ.get(
        "DATABASE_URL", "postgresql://shortener:shortener@localhost:5432/shortener"
    )
    # The most Postgres connections each server process may open. All processes
    # together must stay below Postgres's own limit, which is 100 by default.
    app.config["DATABASE_POOL_SIZE"] = int(os.environ.get("DATABASE_POOL_SIZE", 10))
    # Seconds to wait for Postgres at startup, in case it is still starting too.
    app.config["DATABASE_STARTUP_TIMEOUT"] = 10
    # Seconds to collect clicks in memory before sending them to Redis.
    app.config["CLICK_BUFFER_SECONDS"] = 1
    # Refuse larger requests with a 413, instead of reading them into memory.
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024  # 32 KB
    app.config.update(config or {})

    cache.init_app(app)
    db.init_app(app)
    app.register_blueprint(bp)
    app.cli.add_command(flush_clicks)
    app.cli.add_command(delete_expired)
    app.cli.add_command(worker)
    return app
