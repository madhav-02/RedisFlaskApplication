from flask import Flask

from app.routes import bp


def create_app():
    """Build and return a new Flask app."""
    app = Flask(__name__)
    app.register_blueprint(bp)
    return app
