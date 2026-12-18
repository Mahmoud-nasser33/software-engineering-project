"""NFR-04: error handling and data integrity (Member B).

Covers the friendly error pages, the error log, invalid and missing input on the
board, invitation and member routes, and rollback when a request fails halfway.
"""
import logging

import pytest

from db import get_db
from models.board import Board
from models.board_membership import BoardMembership
from support import add_member, login, make_board, make_stage, make_task, make_user


@pytest.fixture
def quiet_app(app):
    """Show the 500 page instead of letting the test client re-raise the exception."""
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.route("/boom")
    def boom():
        raise RuntimeError("deliberate failure for the NFR-04 test")

    return app


def counts(board_id):
    conn = get_db()
    return {
        "boards": conn.execute("SELECT COUNT(*) FROM boards WHERE board_id = ?", (board_id,)).fetchone()[0],
        "stages": conn.execute("SELECT COUNT(*) FROM stages WHERE board_id = ?", (board_id,)).fetchone()[0],
        "tasks": conn.execute("SELECT COUNT(*) FROM tasks t JOIN stages s ON s.stage_id = t.stage_id "
                              "WHERE s.board_id = ?", (board_id,)).fetchone()[0],
        "members": conn.execute("SELECT COUNT(*) FROM board_memberships WHERE board_id = ?", (board_id,)).fetchone()[0],
    }


# ---------- friendly pages and the log ----------

def test_an_unexpected_error_shows_a_friendly_500_page_without_a_stack_trace(quiet_app):
    reply = quiet_app.test_client().get("/boom")
    assert reply.status_code == 500
    assert b"Something went wrong" in reply.data
    assert b"Traceback" not in reply.data and b"RuntimeError" not in reply.data


def test_the_error_is_logged_with_the_request_and_the_traceback(quiet_app, caplog):
    with caplog.at_level(logging.ERROR):
        quiet_app.test_client().get("/boom")
    text = caplog.text
    assert "GET /boom" in text and "deliberate failure" in text and "Traceback" in text


def test_the_500_page_works_for_a_logged_in_user(quiet_app, db):
    client = quiet_app.test_client()
    login(client, make_user())
    reply = client.get("/boom")
    assert reply.status_code == 500 and b"Back to the dashboard" in reply.data


def test_a_post_only_route_opened_with_get_shows_a_friendly_405(client, db):
    owner = make_user()
    board = make_board(owner)
    login(client, owner)
    reply = client.get(f"/boards/{board}/leave")
    assert reply.status_code == 405 and b"cannot be opened that way" in reply.data


def test_unknown_pages_and_boards_show_the_404_page(client, db):
    login(client, make_user())
    assert client.get("/no/such/page").status_code == 404
    assert client.get("/boards/9999/members").status_code == 403    # not a member: no hint that it exists
    assert client.get("/boards/abc/members").status_code == 404


# ---------- invalid and missing input ----------

@pytest.mark.parametrize("form", [
    {}, {"name": ""}, {"name": "   ", "template_id": "1"}, {"name": "x" * 61, "template_id": "1"},
    {"name": "Ok", "template_id": "abc"}, {"name": "Ok", "template_id": "999"},
])
def test_creating_a_board_with_bad_or_missing_input_is_refused_cleanly(client, db, form):
    login(client, make_user())
    reply = client.post("/boards/new", data=form)
    assert reply.status_code == 400
    assert get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 0


@pytest.mark.parametrize("form", [
    {}, {"email": ""}, {"email": "gina@example.com"}, {"email": "gina@example.com", "role": "god"},
    {"role": "member"}, {"email": "not-an-email", "role": "member"},
])
def test_inviting_with_bad_or_missing_input_shows_an_error_and_saves_nothing(client, db, form):
    owner = make_user("Owen Owner")
    make_user("Gina Guest")
    board = make_board(owner)
    login(client, owner)
    reply = client.post(f"/boards/{board}/invitations", data=form, follow_redirects=True)
    assert reply.status_code == 200 and b"alert-error" in reply.data
    assert get_db().execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0


def test_answering_an_unknown_invitation_is_a_404(client, db):
    login(client, make_user())
    assert client.post("/boards/invitations/999/accept").status_code == 404
    assert client.post("/boards/invitations/999/decline").status_code == 404


def test_member_routes_with_a_non_numeric_id_are_a_404(client, db):
    owner = make_user()
    board = make_board(owner)
    login(client, owner)
    assert client.post(f"/boards/{board}/members/abc/remove").status_code == 404


def test_editing_a_board_with_a_missing_name_keeps_the_old_name(client, db):
    owner = make_user()
    board = make_board(owner, "Keep me")
    login(client, owner)
    reply = client.post(f"/boards/{board}/edit", data={}, follow_redirects=True)
    assert b"Board name is required" in reply.data
    assert Board.get(board).name == "Keep me"


def test_deleting_a_board_with_a_wrong_confirmation_name_deletes_nothing(client, db):
    owner = make_user()
    board = make_board(owner)
    login(client, owner)
    client.post(f"/boards/{board}/delete", data={})
    client.post(f"/boards/{board}/delete", data={"confirm_name": "wrong"})
    assert counts(board)["boards"] == 1


# ---------- rollback: a failure halfway keeps the data intact ----------

def test_a_failure_halfway_through_deleting_a_board_leaves_all_data_intact(quiet_app, monkeypatch):
    """The board rows are really deleted inside the transaction, then the request fails.

    The rollback must bring back the board, its stages, tasks and memberships.
    """
    client = quiet_app.test_client()
    with quiet_app.app_context():
        owner, member = make_user("Olga Owner"), make_user("Mona Member")
        board = make_board(owner, "Precious")
        add_member(board, member, "member")
        stage = make_stage(board, "To Do", 1)
        make_task(stage, owner, "Task one", 1)
        make_task(stage, owner, "Task two", 2)
        before = counts(board)
    assert before == {"boards": 1, "stages": 1, "tasks": 2, "members": 2}

    real_delete = Board.delete

    def delete_then_crash(self):
        real_delete(self)                       # the rows are gone inside the open transaction ...
        assert counts(self.board_id)["boards"] == 0
        raise RuntimeError("crash halfway through the deletion")   # ... then the request fails

    monkeypatch.setattr(Board, "delete", delete_then_crash)
    login(client, owner)
    reply = client.post(f"/boards/{board}/delete", data={"confirm_name": "Precious"})

    assert reply.status_code == 500 and b"Something went wrong" in reply.data
    with quiet_app.app_context():
        assert counts(board) == before
        assert BoardMembership.find(board, owner).role == "owner"


def test_the_database_is_usable_after_a_failed_request(quiet_app, monkeypatch):
    """A rolled-back request must not leave the database locked or in a half-open transaction."""
    client = quiet_app.test_client()
    with quiet_app.app_context():
        owner = make_user()
        board = make_board(owner, "Again")
    real_delete = Board.delete
    monkeypatch.setattr(Board, "delete", lambda self: (real_delete(self), 1 / 0))
    login(client, owner)
    assert client.post(f"/boards/{board}/delete", data={"confirm_name": "Again"}).status_code == 500
    monkeypatch.setattr(Board, "delete", real_delete)
    reply = client.post(f"/boards/{board}/delete", data={"confirm_name": "Again"}, follow_redirects=True)
    assert b"was deleted" in reply.data
    with quiet_app.app_context():
        assert counts(board)["boards"] == 0
