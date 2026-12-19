"""Tests for admin account management (FR-21).

Owner: jana
"""
import pytest

from db import get_db, transaction
from models.user import User

PASSWORD = "password123"
GENERIC = b"Invalid email or password."


def _make(app, email, name, role="user"):
    with app.app_context(), transaction():
        user = User.register(name, email, PASSWORD)
        if role == "admin":
            user.setRole("admin")
        return user.user_id


def _log_in(client, email):
    return client.post("/login", data={"email": email, "password": PASSWORD})


def _row(app, user_id):
    """Returns: (is_active, system_role) read straight from the database."""
    with app.app_context():
        row = get_db().execute(
            "SELECT is_active, system_role FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        return tuple(row)


@pytest.fixture
def admin(app, client):
    admin_id = _make(app, "boss@example.com", "Boss", role="admin")
    _log_in(client, "boss@example.com")
    return admin_id


def test_guest_is_sent_to_the_login_page(client):
    response = client.get("/admin/users")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_normal_user_cannot_open_the_page_or_change_anything(app, client):
    _make(app, "user@example.com", "Normal")
    target = _make(app, "other@example.com", "Other")
    _log_in(client, "user@example.com")

    assert client.get("/admin/users").status_code == 403
    assert client.post(f"/admin/users/{target}/active", data={"active": "0"}).status_code == 403
    assert client.post(f"/admin/users/{target}/role", data={"role": "admin"}).status_code == 403
    assert _row(app, target) == (1, "user")


def test_admin_sees_every_account(app, client, admin):
    _make(app, "ali@example.com", "Ali Hassan")
    response = client.get("/admin/users")
    assert response.status_code == 200
    assert b"Ali Hassan" in response.data
    assert b"Boss" in response.data


def test_search_by_name_or_email_and_the_filters(app, client, admin):
    _make(app, "ali@example.com", "Ali Hassan")
    omar = _make(app, "omar@example.com", "Omar Tarek")
    client.post(f"/admin/users/{omar}/active", data={"active": "0"})

    def names(query):
        """The names shown in the table (the flash message is not counted)."""
        page = client.get(f"/admin/users{query}").data
        table = page.split(b"<tbody>")[1].split(b"</tbody>")[0]
        return {n for n in (b"Boss", b"Ali Hassan", b"Omar Tarek") if n in table}

    assert names("?q=ali") == {b"Ali Hassan"}
    assert names("?q=omar@") == {b"Omar Tarek"}
    assert names("?status=deactivated") == {b"Omar Tarek"}
    assert names("?role=admin") == {b"Boss"}


def test_deactivated_user_cannot_log_in_and_can_be_reactivated(app, client, admin):
    ali = _make(app, "ali@example.com", "Ali Hassan")

    client.post(f"/admin/users/{ali}/active", data={"active": "0"})
    assert _row(app, ali)[0] == 0
    assert GENERIC in _log_in(app.test_client(), "ali@example.com").data

    client.post(f"/admin/users/{ali}/active", data={"active": "1"})
    assert _log_in(app.test_client(), "ali@example.com").status_code == 302


def test_admin_cannot_deactivate_their_own_account(app, client, admin):
    response = client.post(f"/admin/users/{admin}/active", data={"active": "0"},
                           follow_redirects=True)
    assert b"cannot deactivate your own account" in response.data
    assert _row(app, admin)[0] == 1


def test_admin_changes_a_system_role(app, client, admin):
    ali = _make(app, "ali@example.com", "Ali Hassan")

    client.post(f"/admin/users/{ali}/role", data={"role": "admin"})
    assert _row(app, ali)[1] == "admin"

    client.post(f"/admin/users/{ali}/role", data={"role": "user"})   # Boss is still an Admin
    assert _row(app, ali)[1] == "user"


def test_the_last_admin_cannot_be_demoted(app, client, admin):
    response = client.post(f"/admin/users/{admin}/role", data={"role": "user"},
                           follow_redirects=True)
    assert b"At least one active Admin must remain." in response.data
    assert _row(app, admin)[1] == "admin"


def test_model_keeps_one_active_admin_and_rejects_a_wrong_role(app):
    with app.app_context():
        user = User.register("Boss", "boss@example.com", PASSWORD)
        user.setRole("admin")
        with pytest.raises(ValueError):
            user.setActive(False)
        with pytest.raises(ValueError):
            user.setRole("superuser")
        assert user.is_active
