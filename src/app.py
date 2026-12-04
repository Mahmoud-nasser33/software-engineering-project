"""Application entry point.

Creates the Flask app, loads the settings, connects the database and registers
one blueprint per feature area (see Design Document, Section 3.2).

Run with:  python app.py   (from inside the src folder)
"""
from flask import Flask, render_template, session

import db
from config import Config
from controllers.admin import admin_bp
from controllers.auth import auth_bp
from controllers.boards import boards_bp
from controllers.dashboard import dashboard_bp
from controllers.tasks import tasks_bp
from controllers import stages  # noqa: F401  attaches the stage and Board View routes to boards_bp


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(boards_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(admin_bp)

    @app.before_request
    def keep_session_alive():
        # FR-01: the 30-minute limit counts from the last request, not from login
        session.permanent = True

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
