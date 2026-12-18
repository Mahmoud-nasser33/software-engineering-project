"""Shared test fixtures.

Every test gets its own app from the Application Factory, create_app("testing"),
with a fresh database file in pytest's temporary folder, so tests never touch
the real kanban.db and never affect each other.
"""
import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app("testing", {"DATABASE": str(tmp_path / "test.db")})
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
