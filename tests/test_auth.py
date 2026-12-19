"""Tests for FR-01: register, log in and log out.

Owner: jana
"""
from db import get_db, transaction
from models.user import User

EMAIL = "jana@example.com"
PASSWORD = "password123"
GENERIC_ERROR = b"Invalid email or password."


def _create_user(app):
    with app.app_context(), transaction():
        User.register("Jana", EMAIL, PASSWORD)


def _log_in(client, email=EMAIL, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def test_register_stores_a_salted_hash(app, client):
    response = client.post("/register", data={
        "name": "Jana", "email": EMAIL, "password": PASSWORD, "confirm": PASSWORD,
    })
    assert response.status_code == 302          # redirected to the dashboard

    with app.app_context():
        user = User.findByEmail(EMAIL)
        assert user is not None
        assert user.password_hash != PASSWORD    # never stored as plain text
        assert user.checkPassword(PASSWORD)


def test_wrong_password_and_unknown_email_give_the_same_message(app, client):
    _create_user(app)

    wrong_password = _log_in(client, password="not-the-password")
    unknown_email = _log_in(client, email="nobody@example.com")

    assert GENERIC_ERROR in wrong_password.data
    assert GENERIC_ERROR in unknown_email.data
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_deactivated_account_cannot_log_in(app, client):
    _create_user(app)
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET is_active = 0 WHERE email = ?", (EMAIL,))
        db.commit()

    response = _log_in(client)                   # the password is correct

    assert GENERIC_ERROR in response.data
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_log_in_and_log_out(app, client):
    _create_user(app)

    assert _log_in(client).status_code == 302
    with client.session_transaction() as session:
        assert "user_id" in session

    client.post("/logout")
    with client.session_transaction() as session:
        assert "user_id" not in session
