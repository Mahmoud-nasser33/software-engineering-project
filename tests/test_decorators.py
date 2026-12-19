"""Tests for the admin_required decorator (FR-21).

Owner: jana
"""
import pytest

from db import get_db
from decorators import admin_required
from models.user import User

PASSWORD = "password123"


@pytest.fixture
def probe(app):
    """A tiny admin-only route, so the decorator can be tested on its own."""
    app.add_url_rule("/_admin_probe", "admin_probe", admin_required(lambda: "ok"))
    return "/_admin_probe"


def _make_user(app, email, role="user"):
    with app.app_context():
        user = User.register("Test User", email, PASSWORD)
        db = get_db()
        db.execute("UPDATE users SET system_role = ? WHERE user_id = ?", (role, user.user_id))
        db.commit()


def _log_in(client, email):
    client.post("/login", data={"email": email, "password": PASSWORD})


def test_guest_is_sent_to_the_login_page(client, probe):
    response = client.get(probe)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_normal_user_gets_403(app, client, probe):
    _make_user(app, "user@example.com")
    _log_in(client, "user@example.com")
    assert client.get(probe).status_code == 403


def test_admin_is_allowed(app, client, probe):
    _make_user(app, "admin@example.com", role="admin")
    _log_in(client, "admin@example.com")
    response = client.get(probe)
    assert response.status_code == 200
    assert response.data == b"ok"


def test_admin_who_is_deactivated_loses_access_at_once(app, client, probe):
    _make_user(app, "admin@example.com", role="admin")
    _log_in(client, "admin@example.com")
    assert client.get(probe).status_code == 200

    with app.app_context():                      # the session is still open
        db = get_db()
        db.execute("UPDATE users SET is_active = 0 WHERE email = ?", ("admin@example.com",))
        db.commit()

    assert client.get(probe).status_code == 403
