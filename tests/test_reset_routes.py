"""Tests for the simulated password reset pages (FR-02).

Owner: jana
"""
import re

from db import get_db, transaction
from models.user import User

EMAIL = "jana@example.com"
OLD_PASSWORD = "password123"
NEW_PASSWORD = "brandnewpass1"
NEUTRAL = b"If this email belongs to an account"


def _create_user(app):
    with app.app_context(), transaction():
        User.register("Jana", EMAIL, OLD_PASSWORD)


def _request_link(client, email):
    """Ask for a reset link; returns (response, link or None)."""
    response = client.post("/reset", data={"email": email})
    match = re.search(rb'href="(/reset/[^"]+)"', response.data)
    return response, (match.group(1).decode() if match else None)


def _count_tokens(app):
    with app.app_context():
        return get_db().execute("SELECT COUNT(*) FROM password_reset_tokens").fetchone()[0]


def test_unknown_email_gets_the_neutral_message_and_no_token(app, client):
    _create_user(app)

    response, link = _request_link(client, "nobody@example.com")

    assert NEUTRAL in response.data
    assert link is None
    assert _count_tokens(app) == 0


def test_reset_link_changes_the_password(app, client):
    _create_user(app)
    response, link = _request_link(client, EMAIL)
    assert NEUTRAL in response.data
    assert link is not None                      # shown on screen, no email is sent

    response = client.post(link, data={"new_password": NEW_PASSWORD, "confirm": NEW_PASSWORD})
    assert response.status_code == 302

    assert client.post("/login", data={"email": EMAIL, "password": OLD_PASSWORD}).status_code == 200
    assert client.post("/login", data={"email": EMAIL, "password": NEW_PASSWORD}).status_code == 302


def test_reset_link_works_only_once(app, client):
    _create_user(app)
    _, link = _request_link(client, EMAIL)
    client.post(link, data={"new_password": NEW_PASSWORD, "confirm": NEW_PASSWORD})

    assert client.get(link).status_code == 400
    response = client.post(link, data={"new_password": "another-pass1", "confirm": "another-pass1"})
    assert response.status_code == 400


def test_expired_link_is_rejected(app, client):
    _create_user(app)
    _, link = _request_link(client, EMAIL)
    with app.app_context():
        db = get_db()
        db.execute("UPDATE password_reset_tokens SET expires_at = '2000-01-01 00:00:00'")
        db.commit()

    assert client.get(link).status_code == 400


def test_mismatched_passwords_do_not_use_up_the_link(app, client):
    _create_user(app)
    _, link = _request_link(client, EMAIL)

    response = client.post(link, data={"new_password": NEW_PASSWORD, "confirm": "different-pass"})

    assert b"Passwords do not match." in response.data
    assert client.get(link).status_code == 200   # the link still works
