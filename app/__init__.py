import os

from flask import Flask

from app import cache, db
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
    app.config.update(config or {})

    cache.init_app(app)
    db.init_app(app)
    app.register_blueprint(bp)
    return app
