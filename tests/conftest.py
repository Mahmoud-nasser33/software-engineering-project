"""Shared test fixtures.

Every test gets its own app with a fresh database file in a temporary folder,
so tests never touch the real kanban.db and never affect each other.
"""
import pytest

from app import create_app
from config import TestConfig


@pytest.fixture
def app(tmp_path):
    class Config(TestConfig):
        DATABASE = str(tmp_path / "test.db")

    app = create_app(Config)
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    """A database connection inside an app context, for model tests."""
    from db import get_db
    with app.app_context():
        yield get_db()
