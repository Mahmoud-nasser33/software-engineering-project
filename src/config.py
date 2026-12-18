"""Application settings.

Secret values come from environment variables (see .env.example) so they never
end up in the repository.
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# read SECRET_KEY etc. from the .env file in the project root, if there is one
load_dotenv(os.path.join(BASE_DIR, os.pardir, ".env"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    DATABASE = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "kanban.db"))

    # NOTE FOR MEMBER C: LOG_FILE is optional (default: log to stderr only, which is what Docker
    # shows with `docker logs`). Mention it in .env.example if you want a file log.
    # NFR-04: set LOG_FILE (e.g. logs/app.log) to also write errors to a rotating file
    LOG_FILE = os.environ.get("LOG_FILE")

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


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
