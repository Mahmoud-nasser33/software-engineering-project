"""NFR-02: security checks for owner-only routes, password storage and the session cookie.

Owner: jana
"""
import pytest

from db import get_db
from support import add_member, make_board, make_user

PASSWORD = "password123"
BLOCKED = {302, 401, 403}      # login redirect, session ended, or forbidden

OWNER_ONLY_ROUTES = (
    "/boards/{id}/edit",
    "/boards/{id}/archive",
    "/boards/{id}/restore",
    "/boards/{id}/delete",
    "/boards/{id}/invitations",
)


def _snapshot(board_id):
    """The board row, its member count and its invitation count, to compare before and after."""
    db = get_db()
    board = db.execute(
        "SELECT name, is_archived FROM boards WHERE board_id = ?", (board_id,)
    ).fetchone()
    members = db.execute(
        "SELECT COUNT(*) FROM board_memberships WHERE board_id = ?", (board_id,)
    ).fetchone()[0]
    invites = db.execute(
        "SELECT COUNT(*) FROM invitations WHERE board_id = ?", (board_id,)
    ).fetchone()[0]
    return (tuple(board) if board else None, members, invites)


@pytest.mark.parametrize("role", ["guest", "viewer", "member"])
@pytest.mark.parametrize("route", OWNER_ONLY_ROUTES)
def test_owner_only_routes_refuse_everyone_but_the_owner(app, client, role, route):
    with app.app_context():
        owner = make_user("Olivia Owner")
        board_id = make_board(owner, name="Secret board")
        other = None
        if role != "guest":
            other = make_user("Other Person")
            add_member(board_id, other, role)
        before = _snapshot(board_id)

    if other is not None:
        with client.session_transaction() as session:
            session["user_id"] = other

    response = client.post(route.format(id=board_id), data={
        "name": "Hacked", "description": "x", "email": "someone@example.com",
        "role": "member", "confirm_name": "Secret board",
    })

    assert response.status_code in BLOCKED
    with app.app_context():
        assert _snapshot(board_id) == before


def test_database_stores_only_password_hashes(app, client):
    client.post("/register", data={
        "name": "Hash Check", "email": "hash@example.com",
        "password": PASSWORD, "confirm": PASSWORD,
    })

    with app.app_context():
        rows = get_db().execute("SELECT password_hash FROM users").fetchall()

    assert rows
    for row in rows:
        stored = row[0]
        assert PASSWORD not in stored
        assert stored.startswith(("scrypt:", "pbkdf2:"))


def test_session_cookie_is_http_only(app, client):
    response = client.post("/register", data={
        "name": "Cookie Check", "email": "cookie@example.com",
        "password": PASSWORD, "confirm": PASSWORD,
    })

    cookies = [c for c in response.headers.getlist("Set-Cookie") if c.startswith("session=")]

    assert cookies, "the server did not set a session cookie"
    assert all("HttpOnly" in cookie for cookie in cookies)
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True

