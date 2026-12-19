"""Integration tests for the boards routes (Member B, bonus item 3).

Unlike most route tests, these use no shortcuts: people register and log in through the
real pages with app.test_client(), then work through whole flows (board life cycle,
invitations, members, activity log), so the controllers and models are exercised together.
"""
import pytest

from db import get_db
from models.invitation import Invitation


def register_and_login(client, name, email):
    password = "secret123"
    client.post("/register", data={"name": name, "email": email, "password": password, "confirm": password})
    client.post("/logout")
    reply = client.post("/login", data={"email": email, "password": password})
    assert reply.status_code == 302
    return client


@pytest.fixture
def owen(app):
    return register_and_login(app.test_client(), "Owen Owner", "owen@example.com")


@pytest.fixture
def gina(app):
    return register_and_login(app.test_client(), "Gina Guest", "gina@example.com")


def new_board(client, name="Launch", template_id=1):
    reply = client.post("/boards/new", data={"name": name, "description": "d", "template_id": template_id})
    assert reply.status_code == 302
    return int(reply.headers["Location"].rstrip("/").split("/")[-1])


def test_board_life_cycle_from_create_to_delete(owen):
    board = new_board(owen)
    assert b"Launch" in owen.get("/boards/").data
    page = owen.get(f"/boards/{board}")
    assert page.status_code == 200 and b"To Do" in page.data and b"In Progress" in page.data

    owen.post(f"/boards/{board}/edit", data={"name": "Launch 2", "description": "new"})
    assert b"Launch 2" in owen.get(f"/boards/{board}/settings").data

    owen.post(f"/boards/{board}/archive")
    assert b"Archived" in owen.get(f"/boards/{board}").data
    owen.post(f"/boards/{board}/restore")
    assert b"Archived" not in owen.get(f"/boards/{board}").data

    owen.post(f"/boards/{board}/delete", data={"confirm_name": "Launch 2"})
    assert owen.get(f"/boards/{board}").status_code == 404
    assert b"Launch 2" not in owen.get("/boards/").data


def test_activity_log_page_shows_and_filters_what_happened(owen):
    board = new_board(owen)
    owen.post(f"/boards/{board}/edit", data={"name": "Renamed", "description": ""})
    page = owen.get(f"/boards/{board}/activity")
    assert b"Created the board" in page.data and b"Renamed the board" in page.data
    filtered = owen.get(f"/boards/{board}/activity?action=board_renamed")
    assert b"Renamed the board" in filtered.data and b"Created the board" not in filtered.data


def test_invite_accept_work_on_the_board_then_leave(owen, gina, app):
    board = new_board(owen)
    owen.post(f"/boards/{board}/invitations", data={"email": "gina@example.com", "role": "member"})

    assert b"Launch" in gina.get("/boards/invitations").data
    assert gina.get(f"/boards/{board}").status_code == 403            # not a member yet
    invitation = Invitation.pendingFor
    with app.app_context():
        inv_id = invitation(2)[0].invitation_id
    assert gina.post(f"/boards/invitations/{inv_id}/accept").status_code == 302

    assert gina.get(f"/boards/{board}").status_code == 200
    assert gina.get(f"/boards/{board}/settings").status_code == 403    # members cannot open owner pages
    assert b"Gina Guest" in owen.get(f"/boards/{board}/members").data
    assert b"Gina Guest" in owen.get(f"/boards/{board}/activity").data

    gina.post(f"/boards/{board}/leave")
    assert gina.get(f"/boards/{board}").status_code == 403
    assert b"Gina Guest" not in owen.get(f"/boards/{board}/members").data.split(b"Invite someone")[0]


def test_transfer_ownership_then_the_old_owner_can_leave(owen, gina, app):
    board = new_board(owen)
    owen.post(f"/boards/{board}/invitations", data={"email": "gina@example.com", "role": "viewer"})
    with app.app_context():
        inv_id = get_db().execute("SELECT invitation_id FROM invitations").fetchone()[0]
    gina.post(f"/boards/invitations/{inv_id}/accept")

    owen.post(f"/boards/{board}/leave")                       # refused while still the owner
    assert owen.get(f"/boards/{board}").status_code == 200
    owen.post(f"/boards/{board}/transfer", data={"new_owner_id": 2})
    assert gina.get(f"/boards/{board}/settings").status_code == 200
    assert owen.get(f"/boards/{board}/settings").status_code == 403
    owen.post(f"/boards/{board}/leave")
    assert owen.get(f"/boards/{board}").status_code == 403


def test_duplicate_board_end_to_end(owen):
    board = new_board(owen, "Original", template_id=2)
    reply = owen.post(f"/boards/{board}/duplicate", follow_redirects=True)
    assert b"Copy of Original" in reply.data and b"Sprint To Do" in reply.data
    assert b"Copy of Original" in owen.get("/boards/").data


def test_guests_and_strangers_are_kept_out_of_every_board_page(owen, gina, app):
    board = new_board(owen)
    guest = app.test_client()
    pages = ["", "/settings", "/members", "/activity"]
    for suffix in pages:
        assert guest.get(f"/boards/{board}{suffix}").status_code == 302      # sent to the login page
        assert gina.get(f"/boards/{board}{suffix}").status_code == 403       # logged in, not a member
    for action in ("edit", "archive", "restore", "delete", "leave", "transfer", "invitations", "duplicate"):
        assert gina.post(f"/boards/{board}/{action}").status_code == 403
    assert gina.get("/boards/").status_code == 200 and b"Launch" not in gina.get("/boards/").data
