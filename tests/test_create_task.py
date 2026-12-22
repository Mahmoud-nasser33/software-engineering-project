"""Tests for task creation: FR-10 (Member B), checked against the WIP limit (FR-09)."""
import pytest

from db import get_db
from models.stage import Stage
from models.task import Task
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user


@pytest.fixture
def board(db):
    owner, member, viewer = make_user("Mona Adel"), make_user("Ali Hassan"), make_user("Sara Nabil")
    board_id = make_board(owner)
    add_member(board_id, member, "member")
    add_member(board_id, viewer, "viewer")
    return {
        "id": board_id, "owner": owner, "member": member, "viewer": viewer,
        "todo": make_stage(board_id, "To Do", 1),
        "limited": make_stage(board_id, "Review", 2, wip_limit=1),
    }


def titles(stage_id):
    return [t.title for t in Task.forStage(stage_id)]


def create(client, stage_id, **fields):
    return client.post("/tasks", data={"stage_id": stage_id, **fields})


# ---------- Task.create (model) ----------

def test_new_task_goes_to_the_top_of_its_stage(board):
    stage = Stage.get(board["todo"])
    Task.create(stage, board["owner"], "First")
    Task.create(stage, board["owner"], "Second")
    assert titles(board["todo"]) == ["Second", "First"]


def test_new_task_has_the_given_fields_and_defaults(board):
    task = Task.create(Stage.get(board["todo"]), board["owner"], "  Write report  ", "  details  ", "High")
    assert (task.title, task.description, task.priority) == ("Write report", "details", "High")
    assert task.created_by == board["owner"] and task.is_blocked == 0

    plain = Task.create(Stage.get(board["todo"]), board["owner"], "Plain")
    assert plain.priority == "Medium" and plain.description is None


@pytest.mark.parametrize("bad_title", ["", "   ", None, "x" * 101])
def test_create_rejects_an_empty_or_too_long_title(board, bad_title):
    with pytest.raises(ValueError):
        Task.create(Stage.get(board["todo"]), board["owner"], bad_title)
    assert titles(board["todo"]) == []


def test_a_title_of_exactly_100_characters_is_accepted(board):
    assert len(Task.create(Stage.get(board["todo"]), board["owner"], "x" * 100).title) == 100


def test_create_rejects_an_unknown_priority(board):
    with pytest.raises(ValueError, match="Priority"):
        Task.create(Stage.get(board["todo"]), board["owner"], "Task", priority="Urgent")


# ---------- the create route ----------

def test_member_adds_a_task_and_it_is_logged(client, board):
    login(client, board["member"])
    response = create(client, board["todo"], title="Fix login bug", description="Crash on empty email",
                      priority="High")

    assert response.status_code == 302 and response.headers["Location"].endswith(f"/boards/{board['id']}")
    task = Task.forStage(board["todo"])[0]
    assert (task.title, task.priority, task.created_by) == ("Fix login bug", "High", board["member"])
    entries = log_entries(board["id"])
    assert [e["action_type"] for e in entries] == ["task_created"]
    assert entries[0]["task_id"] == task.task_id and "Fix login bug" in entries[0]["details"]


def test_owner_can_add_a_task_with_json(client, board):
    login(client, board["owner"])
    response = client.post("/tasks", json={"stage_id": board["todo"], "title": "Plan sprint"})
    assert response.status_code == 200 and response.json["ok"] is True
    assert titles(board["todo"]) == ["Plan sprint"]


def test_new_task_appears_on_the_board_page(client, board):
    login(client, board["member"])
    create(client, board["todo"], title="Visible card")
    assert "Visible card" in client.get(f"/boards/{board['id']}").get_data(as_text=True)


@pytest.mark.parametrize("bad_title", ["", "   ", "x" * 101])
def test_empty_or_too_long_title_is_rejected_and_nothing_is_saved(client, board, bad_title):
    login(client, board["member"])
    response = client.post("/tasks", json={"stage_id": board["todo"], "title": bad_title})
    assert response.status_code == 400
    assert titles(board["todo"]) == [] and log_entries(board["id"]) == []


def test_viewer_cannot_add_a_task(client, board):
    login(client, board["viewer"])
    response = client.post("/tasks", json={"stage_id": board["todo"], "title": "Sneaky"})
    assert response.status_code == 403
    assert titles(board["todo"]) == []


def test_a_stranger_cannot_add_a_task(client, board):
    login(client, make_user("Outsider", "out@example.com"))
    response = client.post("/tasks", json={"stage_id": board["todo"], "title": "Sneaky"})
    assert response.status_code == 403
    assert titles(board["todo"]) == []


def test_a_full_stage_refuses_the_new_task(client, board):
    make_task(board["limited"], board["owner"], title="Already here")
    login(client, board["member"])
    response = client.post("/tasks", json={"stage_id": board["limited"], "title": "One too many"})
    assert response.status_code == 409 and "full" in response.json["message"]
    assert titles(board["limited"]) == ["Already here"]
    assert log_entries(board["id"]) == []


def test_a_stage_below_its_limit_accepts_the_task(client, board):
    login(client, board["member"])
    assert client.post("/tasks", json={"stage_id": board["limited"], "title": "Fits"}).status_code == 200


def test_archived_board_is_read_only(client, board):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (board["id"],))
    get_db().commit()
    login(client, board["owner"])
    response = client.post("/tasks", json={"stage_id": board["todo"], "title": "Late idea"})
    assert response.status_code == 409
    assert titles(board["todo"]) == []


def test_unknown_stage_gives_404_and_missing_stage_gives_400(client, board):
    login(client, board["owner"])
    assert client.post("/tasks", json={"stage_id": 9999, "title": "x"}).status_code == 404
    assert client.post("/tasks", json={"title": "x"}).status_code == 400


def test_guest_cannot_add_a_task(client, board):
    response = create(client, board["todo"], title="Anonymous")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert titles(board["todo"]) == []


def test_add_task_form_is_shown_to_members_but_not_to_viewers(client, board):
    login(client, board["member"])
    assert 'class="add-task"' in client.get(f"/boards/{board['id']}").get_data(as_text=True)
    login(client, board["viewer"])
    assert 'class="add-task"' not in client.get(f"/boards/{board['id']}").get_data(as_text=True)
