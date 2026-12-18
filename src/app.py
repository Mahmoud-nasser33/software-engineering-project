"""Application Factory (Bonus 1B).

Owner: Member C

create_app(config_name) builds a new, fully set-up Flask app each time it is
called: it loads the settings for the chosen environment, connects the
DatabaseManager (db.py), registers one blueprint per feature area (Design
Document, Section 3.2) and the error pages. Nothing is created at import time,
so tests, the development server and gunicorn each get their own app.

    create_app("development")   python app.py, flask --app app ...
    create_app("testing")       pytest (tests/conftest.py)
    create_app("production")    Docker: gunicorn "app:create_app('production')"

Without a name the FLASK_CONFIG environment variable is used (default "development").
"""
import os

from flask import Flask, render_template, session

from config import config_by_name
from db import DatabaseManager


def create_app(config_name=None, overrides=None):
    """Returns: a new Flask app.

    config_name: "development", "testing" or "production" (a config class is
    also accepted, for older code). overrides: extra settings applied before
    the database is connected, e.g. {"DATABASE": path} in a test.
    """
    config_class = _config_class(config_name)

    app = Flask(__name__)
    app.config.from_object(config_class)
    app.config.update(overrides or {})
    config_class.init_app(app)

    DatabaseManager.instance().init_app(app)
    _register_blueprints(app)
    _register_request_hooks(app)
    _register_error_pages(app)
    return app


def _config_class(config_name):
    if isinstance(config_name, type):
        return config_name
    name = (config_name or os.environ.get("FLASK_CONFIG") or "development").lower()
    if name not in config_by_name:
        raise ValueError(f"Unknown configuration {name!r}. Use one of: {', '.join(config_by_name)}.")
    return config_by_name[name]


def _register_blueprints(app):
    # imported here, not at the top, so importing app.py never builds routes or touches the database
    from controllers.admin import admin_bp
    from controllers.auth import auth_bp
    from controllers.boards import boards_bp
    from controllers.dashboard import dashboard_bp
    from controllers.tasks import tasks_bp
    from controllers import stages  # noqa: F401  attaches the stage and Board View routes to boards_bp

    for blueprint in (auth_bp, dashboard_bp, boards_bp, tasks_bp, admin_bp):
        app.register_blueprint(blueprint)


def _register_request_hooks(app):
    @app.before_request
    def keep_session_alive():
        # FR-01: the 30-minute limit counts from the last request, not from login
        session.permanent = True


def _register_error_pages(app):
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404


if __name__ == "__main__":
    application = create_app("development")
    application.run(debug=application.config["DEBUG"])
