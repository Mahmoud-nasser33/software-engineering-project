"""Tests for the dashboard page (FR-20).

Owner: jana
"""
from db import transaction
from models.board import Board
from models.user import User

EMAIL = "jana@example.com"
PASSWORD = "password123"


def _register(client):
    client.post("/register", data={
        "name": "Jana", "email": EMAIL, "password": PASSWORD, "confirm": PASSWORD,
    })


def _add_board(app, name, archived=False):
    with app.app_context():
        user = User.findByEmail(EMAIL)
        with transaction():
            board = Board.create(name, None, 1, user.user_id)    # template 1 = Basic
            if archived:
                board.archive()


def test_guest_sees_the_welcome_page_not_the_dashboard(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Assigned to me" not in response.data


def test_dashboard_shows_the_five_counters(client):
    _register(client)
    response = client.get("/")
    for label in (b"Assigned to me", b"Overdue", b"Due in 7 days", b"Blocked", b"Stale"):
        assert label in response.data


def test_new_user_without_boards_is_asked_to_create_one(client):
    _register(client)
    response = client.get("/")
    assert b"You have no boards yet" in response.data
    assert b"New board" in response.data


def test_dashboard_lists_active_boards_but_not_archived_ones(app, client):
    _register(client)
    _add_board(app, "Active project")
    _add_board(app, "Old project", archived=True)

    response = client.get("/")

    assert b"Active project" in response.data
    assert b"Old project" not in response.data
