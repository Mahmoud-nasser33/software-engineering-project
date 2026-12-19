"""Integration tests: the stage and Board View routes end to end (Bonus 3, Member C).

Each test drives the real app through Flask's test client, app.test_client():
HTTP request -> blueprint route -> model -> repository -> SQLite, and checks
the HTTP answer and what was saved. They cover the error paths of
controllers/stages.py: logged out, not allowed, unknown ids, archived board,
invalid input.
"""
import pytest

from db import get_db
from support import add_member, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    done = make_stage(board_id, "Done", 2)
    return {"id": board_id, "owner": owner, "todo": todo, "done": done}


def routes(board):
    """Every stage route with a valid form, as (method, url, form)."""
    b, s = board["id"], board["todo"]
    return [
        ("get", f"/boards/{b}", None),
        ("get", f"/boards/{b}/settings", None),
        ("post", f"/boards/{b}/stages", {"name": "Review"}),
        ("post", f"/boards/{b}/stages/{s}", {"name": "Backlog", "wip_limit": ""}),
        ("post", f"/boards/{b}/stages/{s}/move", {"direction": "down"}),
        ("post", f"/boards/{b}/stages/{s}/delete", None),
    ]


def call(client, method, url, form):
    return getattr(client, method)(url, data=form)


def stage_names(board_id):
    rows = get_db().execute("SELECT name FROM stages WHERE board_id = ? ORDER BY position", (board_id,))
    return [r[0] for r in rows]


def test_logged_out_user_is_sent_to_log_in_and_nothing_changes(client, board):
    for method, url, form in routes(board):
        response = call(client, method, url, form)
        assert response.status_code == 302, url
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_team_member_cannot_use_owner_routes(client, board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    login(client, member)
    for method, url, form in routes(board)[1:]:              # all but the Board View
        assert call(client, method, url, form).status_code == 403, url
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_unknown_board_and_stage_of_another_board_give_404(client, board):
    login(client, board["owner"])
    assert client.get("/boards/99999").status_code == 404
    other = make_board(board["owner"], name="Other board")
    foreign_stage = make_stage(other, "Elsewhere", 1)
    for action in ("", "/move", "/delete"):
        url = f"/boards/{board['id']}/stages/{foreign_stage}{action}"
        assert client.post(url, data={"name": "x", "direction": "up"}).status_code == 404, url


def test_archived_board_refuses_every_stage_change(client, board):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (board["id"],))
    get_db().commit()
    login(client, board["owner"])
    for method, url, form in routes(board)[2:]:              # the changing routes
        response = call(client, method, url, form)
        assert response.status_code == 302 and response.headers["Location"].endswith("/settings"), url
    assert stage_names(board["id"]) == ["To Do", "Done"]
    page = client.get(f"/boards/{board['id']}/settings", follow_redirects=True).get_data(as_text=True)
    assert "archived and read-only" in page                  # the reason is shown to the owner


@pytest.mark.parametrize("bad", ["abc", "0", "-2", "1.5"])
def test_invalid_wip_limit_shows_the_form_again_with_400(client, board, bad):
    login(client, board["owner"])
    added = client.post(f"/boards/{board['id']}/stages", data={"name": "Review", "wip_limit": bad})
    changed = client.post(f"/boards/{board['id']}/stages/{board['todo']}", data={"name": "To Do", "wip_limit": bad})
    assert added.status_code == 400 and changed.status_code == 400
    assert "positive whole number" in added.get_data(as_text=True)
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_owner_full_stage_flow_through_http(client, board):
    login(client, board["owner"])
    b = board["id"]
    assert client.post(f"/boards/{b}/stages", data={"name": "Review", "wip_limit": "2"}).status_code == 302
    review = get_db().execute("SELECT stage_id FROM stages WHERE name = 'Review'").fetchone()[0]
    client.post(f"/boards/{b}/stages/{review}/move", data={"direction": "up"})
    assert stage_names(b) == ["To Do", "Review", "Done"]

    # moving the first stage further left changes nothing
    client.post(f"/boards/{b}/stages/{board['todo']}/move", data={"direction": "up"})
    assert stage_names(b) == ["To Do", "Review", "Done"]

    # a limit below the current count is saved with a warning (UC-09 3b)
    for n in range(3):
        make_task(review, board["owner"], title=f"Card {n}", position=n + 1)
    saved = client.post(f"/boards/{b}/stages/{review}", data={"name": "Review", "wip_limit": "1"},
                        follow_redirects=True)
    assert "more than its new limit" in saved.get_data(as_text=True)

    # a stage that still holds tasks cannot be deleted
    refused = client.post(f"/boards/{b}/stages/{review}/delete")
    assert refused.status_code == 400 and "still holds 3 tasks" in refused.get_data(as_text=True)
    assert client.post(f"/boards/{b}/stages/{board['done']}/delete").status_code == 302
    assert stage_names(b) == ["To Do", "Review"]
