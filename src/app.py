"""Application entry point.

Creates the Flask app, loads the settings, connects the database and registers
one blueprint per feature area (see Design Document, Section 3.2).

Run with:  python app.py   (from inside the src folder)
"""
import os
import logging
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template, request, session

import db
from config import config_by_name
from controllers.admin import admin_bp
from controllers.auth import auth_bp
from controllers.boards import boards_bp
from controllers.dashboard import dashboard_bp
from controllers.help import help_bp
from controllers.notifications import notifications_bp
from controllers.stages import stages_bp
from controllers.tasks import tasks_bp


# NOTE FOR MEMBERS A AND C (Member B, FR-06 and NFR-04 added to this file):
# - configure_logging(), the 400 / 405 / 500 error handlers and the invitation_badge context
#   processor live in create_app(). If you rewrite create_app() (Member C, bonus 1B
#   create_app(config_name)) keep all of them. The tests in tests/test_error_handling.py and
#   tests/test_invitations.py check them.
# - tests/test_error_handling.py turns PROPAGATE_EXCEPTIONS off on the test app to see the 500 page.


def configure_logging(app):
    """NFR-04: errors are written to the log with the request and the full traceback.

    The log goes to stderr (so `docker logs` shows it) and, when LOG_FILE is set,
    also to a rotating file.
    """
    formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    if not any(getattr(h, "_kanban", False) for h in app.logger.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        stream._kanban = True
        app.logger.addHandler(stream)
    log_file = app.config.get("LOG_FILE")
    if log_file and not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
        file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        file_handler.setFormatter(formatter)
        app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)


def create_app(config_name=None, overrides=None):
    config_class = _config_class(config_name)

    app = Flask(__name__)
    app.config.from_object(config_class)
    app.config.update(overrides or {})
    config_class.init_app(app)
    configure_logging(app)

    db.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(boards_bp)
    app.register_blueprint(stages_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(help_bp)

    @app.before_request
    def keep_session_alive():
        # FR-01: the 30-minute limit counts from the last request, not from login
        session.permanent = True

    @app.context_processor
    def invitation_badge():
        """FR-06: the number on the Invitations link in the header."""
        if "user_id" not in session:
            return {}
        from models.invitation import Invitation
        try:
            return {"pending_invitation_count": len(Invitation.pendingFor(session["user_id"]))}
        except Exception:  # the header must never break a page
            app.logger.exception("Could not count pending invitations")
            return {}

    @app.context_processor
    def notification_badge():
        """FR-22: the number of unread notifications on the Notifications link."""
        if "user_id" not in session:
            return {}
        from models.notification import Notification
        try:
            return {"unread_notification_count": Notification.unreadCount(session["user_id"])}
        except Exception:  # the header must never break a page
            app.logger.exception("Could not count unread notifications")
            return {}

    @app.context_processor
    def sidebar_boards():
        """The "My boards" list in the sidebar: the user's active boards, at most eight."""
        if "user_id" not in session:
            return {}
        from models.board import Board
        try:
            boards = [b for b in Board.forUser(session["user_id"]) if not b.is_archived]
            return {"sidebar_boards": boards[:8]}
        except Exception:  # the sidebar must never break a page
            app.logger.exception("Could not list the sidebar boards")
            return {}

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(400)
    def bad_request(_error):
        return render_template("errors/400.html"), 400

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return render_template("errors/405.html"), 405

    @app.errorhandler(500)
    def server_error(error):
        """NFR-04: a friendly page instead of a stack trace; the details go to the log.

        db.transaction() has already rolled back any half-finished change.
        """
        app.logger.error(
            "Unhandled error on %s %s (user %s): %r", request.method, request.path,
            session.get("user_id"), getattr(error, "original_exception", error),
            exc_info=getattr(error, "original_exception", None) or True,
        )
        db.close_db()
        return render_template("errors/500.html"), 500

    return app


def _config_class(config_name):
    if isinstance(config_name, type):
        return config_name
    name = (config_name or os.environ.get("FLASK_CONFIG") or "development").lower()
    if name not in config_by_name:
        raise ValueError(
            f"Unknown configuration {name!r}. Use one of: {', '.join(config_by_name)}."
        )
    return config_by_name[name]


if __name__ == "__main__":
    create_app().run(debug=True)
