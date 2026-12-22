"""Tests for the task panel: FR-11 (edit, Block, delete, conflict check). Owner: Member D."""
import pytest

from db import get_db
from models.task import Task
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Sara Ahmed")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    task = make_task(todo, owner, title="Write report")
    return {"id": board_id, "owner": owner, "task": task}


def row(task_id):
    return get_db().execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()


def edit(client, board, **overrides):
    data = {"title": "Final report", "description": "", "priority": "High", "due_date": "",
            "updated_at": row(board["task"])["updated_at"]}
    data.update(overrides)
    return client.post(f"/tasks/{board['task']}/edit", json=data)


def test_block_needs_a_reason_and_unblock_clears_it(board):
    task = Task.get(board["task"])

    with pytest.raises(ValueError):
        task.block("   ")
    with pytest.raises(ValueError):
        task.block("x" * 101)
    assert row(board["task"])["is_blocked"] == 0

    task.block("waiting for the API key")
    assert row(board["task"])["is_blocked"] == 1
    assert row(board["task"])["blocked_reason"] == "waiting for the API key"

    task.unblock()
    assert row(board["task"])["is_blocked"] == 0
    assert row(board["task"])["blocked_reason"] is None


def test_update_rejects_bad_title_priority_and_date(board):
    task = Task.get(board["task"])

    for bad_title in ("", "   ", "a" * 101):
        with pytest.raises(ValueError):
            task.update(bad_title, "", "Low")
    with pytest.raises(ValueError):
        task.update("Ok", "", "Urgent")
    with pytest.raises(ValueError):
        task.update("Ok", "", "Low", "not-a-date")
    assert row(board["task"])["title"] == "Write report"


def test_member_edits_task_and_edit_is_logged(client, board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    login(client, member)

    response = edit(client, board, description="Chapters 1 to 3", due_date="2030-01-15")

    assert response.status_code == 200
    saved = row(board["task"])
    assert saved["title"] == "Final report"
    assert saved["priority"] == "High"
    assert saved["description"] == "Chapters 1 to 3"
    assert str(saved["due_date"]) == "2030-01-15"
    assert log_entries(board["id"])[-1] == {
        "action_type": "task_edited",
        "details": 'Edited "Final report"',
        "task_id": board["task"],
    }


def test_edit_over_a_newer_change_is_refused(client, board):
    login(client, board["owner"])

    response = edit(client, board, updated_at="2000-01-01 00:00:00")

    assert response.status_code == 409
    assert "Reload" in response.json["message"]
    assert row(board["task"])["title"] == "Write report"      # nothing overwritten
    assert log_entries(board["id"]) == []


def test_blank_title_is_rejected_by_the_route(client, board):
    login(client, board["owner"])

    response = edit(client, board, title="")

    assert response.status_code == 400
    assert row(board["task"])["title"] == "Write report"


def test_block_route_needs_a_reason_then_unblock_works(client, board):
    login(client, board["owner"])
    url = f"/tasks/{board['task']}"

    assert client.post(f"{url}/block", json={"reason": ""}).status_code == 400
    assert row(board["task"])["is_blocked"] == 0

    assert client.post(f"{url}/block", json={"reason": "waiting for API key"}).status_code == 200
    assert row(board["task"])["is_blocked"] == 1
    assert log_entries(board["id"])[-1]["action_type"] == "task_blocked"

    assert client.post(f"{url}/unblock", json={}).status_code == 200
    assert row(board["task"])["is_blocked"] == 0
    assert log_entries(board["id"])[-1]["action_type"] == "task_unblocked"


def test_only_the_owner_can_delete_a_task(client, board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    login(client, member)
    assert client.post(f"/tasks/{board['task']}/delete", json={}).status_code == 403
    assert row(board["task"]) is not None

    login(client, board["owner"])
    assert client.post(f"/tasks/{board['task']}/delete", json={}).status_code == 200
    assert row(board["task"]) is None
    assert log_entries(board["id"])[-1] == {
        "action_type": "task_deleted",
        "details": 'Deleted "Write report"',
        "task_id": None,                                       # the entry survives the deleted task
    }


def test_viewer_can_open_the_panel_but_not_change_anything(client, board):
    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)

    page = client.get(f"/tasks/{board['task']}")

    assert page.status_code == 200
    assert "Write report" in page.get_data(as_text=True)
    assert edit(client, board).status_code == 403
    assert client.post(f"/tasks/{board['task']}/block", json={"reason": "x"}).status_code == 403
    assert row(board["task"])["title"] == "Write report"


def test_owner_sees_all_controls_and_viewer_does_not(client, board):
    login(client, board["owner"])
    page = client.get(f"/tasks/{board['task']}").get_data(as_text=True)
    assert "Mark as Blocked" in page
    assert "Delete task" in page
    assert "Save assignee" in page

    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)
    page = client.get(f"/tasks/{board['task']}").get_data(as_text=True)
    assert "Delete task" not in page
    assert "Mark as Blocked" not in page


def test_edit_form_redirects_back_to_the_panel(client, board):
    login(client, board["owner"])

    response = client.post(f"/tasks/{board['task']}/edit", data={
        "title": "Final report", "description": "", "priority": "Low", "due_date": "",
        "updated_at": row(board["task"])["updated_at"],
    })

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/tasks/{board['task']}")
    assert row(board["task"])["title"] == "Final report"


def test_pages_have_what_the_task_window_needs(client, board):
    """task_window.js opens a card's link and shows .task-layout from the task page in a window."""
    login(client, board["owner"])
    task_url = f"/tasks/{board['task']}"
    board_page = client.get(f"/boards/{board['id']}").data.decode()
    assert "js/task_window.js" in board_page and "js/mentions.js" in board_page
    assert f'class="card-title" href="{task_url}"' in board_page
    task_page = client.get(task_url).data.decode()
    assert 'class="task-layout' in task_page and 'id="task-title"' in task_page
