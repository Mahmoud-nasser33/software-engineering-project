"""Tests for the assign route: FR-12 (POST /tasks/<id>/assign). Owner: Member D."""
import pytest

from db import get_db
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Sara Ahmed")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    task = make_task(todo, owner, title="Write report")
    return {"id": board_id, "owner": owner, "task": task}


def assign(client, task_id, assignee_id):
    return client.post(f"/tasks/{task_id}/assign", json={"assignee_id": assignee_id})


def assignee_of(task_id):
    return get_db().execute("SELECT assignee_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()[0]


def test_member_assigns_a_teammate_and_it_is_logged(client, board):
    ali = make_user("Ali Hassan")
    add_member(board["id"], ali, "member")
    login(client, board["owner"])

    response = assign(client, board["task"], ali)

    assert response.status_code == 200
    assert assignee_of(board["task"]) == ali
    assert log_entries(board["id"])[-1] == {
        "action_type": "task_assigned",
        "details": 'Assigned "Write report" to Ali Hassan',
        "task_id": board["task"],
    }


def test_server_rejects_assigning_a_non_member(client, board):
    stranger = make_user("Noor Samir")
    login(client, board["owner"])

    response = assign(client, board["task"], stranger)

    assert response.status_code == 400
    assert assignee_of(board["task"]) is None
    assert log_entries(board["id"]) == []


def test_empty_value_unassigns_the_task(client, board):
    login(client, board["owner"])
    assign(client, board["task"], board["owner"])

    response = assign(client, board["task"], None)

    assert response.status_code == 200
    assert assignee_of(board["task"]) is None
    assert log_entries(board["id"])[-1]["details"] == 'Unassigned "Write report"'


def test_viewer_and_logged_out_user_cannot_assign(client, board):
    assert assign(client, board["task"], board["owner"]).status_code == 401

    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)
    assert assign(client, board["task"], board["owner"]).status_code == 403
    assert assignee_of(board["task"]) is None


def test_assign_form_redirects_back_to_the_board(client, board):
    login(client, board["owner"])

    response = client.post(f"/tasks/{board['task']}/assign", data={"assignee_id": str(board["owner"])})

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/boards/{board['id']}")
    assert assignee_of(board["task"]) == board["owner"]
