"""Application settings, one class per environment (Bonus 1B, Application Factory).

Owner: Member C

create_app(config_name) in app.py picks one of these by name:

    "development"  local work: debug on, database src/kanban.db
    "testing"      pytest: a new, empty database file for every app, so tests never
                   touch real data and never affect each other
    "production"   Docker: debug off, and the app refuses to start without a real SECRET_KEY

Secrets and paths are read from the environment (the .env file, see .env.example)
when an app is created, in init_app(), not when this module is imported. So two
apps in the same process can have different settings, and nothing here is
global state.
"""
import os
import tempfile
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE_DIR, os.pardir, ".env")

DEV_SECRET = "dev-only-change-me"
PLACEHOLDER_SECRETS = {DEV_SECRET, "change-this-to-a-long-random-string", ""}


class Config:
    """Settings shared by every environment."""

    SECRET_KEY = DEV_SECRET
    DATABASE = os.path.join(BASE_DIR, "kanban.db")
    DEBUG = False
    TESTING = False

    # FR-01: a session ends after 30 minutes without activity
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # FR-02: reset links are valid for 15 minutes
    RESET_TOKEN_MINUTES = 15
    # FR-06: invitations expire after 7 days
    INVITATION_DAYS = 7
    # FR-03: avatar upload limit (2 MB)
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    AVATAR_FOLDER = os.path.join(BASE_DIR, "static", "avatars")

    @classmethod
    def init_app(cls, app):
        """Read the environment into app.config. Called by create_app() for this app only."""
        load_dotenv(ENV_FILE)
        if os.environ.get("SECRET_KEY"):
            app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
        if os.environ.get("DATABASE_PATH"):
            app.config["DATABASE"] = os.environ["DATABASE_PATH"]


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    DATABASE = None        # None = a fresh temporary file for each app

    @classmethod
    def init_app(cls, app):
        # never read .env: tests must not depend on a developer's machine or real database
        if not app.config.get("DATABASE"):
            folder = tempfile.mkdtemp(prefix="kanban-test-")
            app.config["DATABASE"] = os.path.join(folder, "test.db")


class ProductionConfig(Config):
    DEBUG = False

    @classmethod
    def init_app(cls, app):
        super().init_app(app)
        if app.config.get("SECRET_KEY", "") in PLACEHOLDER_SECRETS:
            raise RuntimeError(
                "SECRET_KEY is not set. Put a long random value in .env or pass it with -e SECRET_KEY=..."
            )


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

# old name, kept so code written before the factory refactor keeps working
TestConfig = TestingConfig
