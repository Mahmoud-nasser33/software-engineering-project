"""Tests for the Board Settings stage routes (FR-08)."""
import pytest

from models.stage import Stage
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    done = make_stage(board_id, "Done", 2)
    return {"id": board_id, "owner": owner, "todo": todo, "done": done}


def stage_names(board_id):
    return [s.name for s in Stage.forBoard(board_id)]


def test_owner_sees_the_settings_page(client, board):
    login(client, board["owner"])
    response = client.get(f"/boards/{board['id']}/settings")
    assert response.status_code == 200
    assert b"Stages" in response.data


@pytest.mark.parametrize("role", ["member", "viewer"])
def test_only_the_owner_can_manage_stages(client, board, role):
    user = make_user("Ali Hassan")
    add_member(board["id"], user, role)
    login(client, user)

    assert client.get(f"/boards/{board['id']}/settings").status_code == 403
    assert client.post(f"/boards/{board['id']}/stages", data={"name": "Review"}).status_code == 403
    assert client.post(f"/boards/{board['id']}/stages/{board['todo']}/delete").status_code == 403
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_owner_adds_stage_at_the_right_end(client, board):
    login(client, board["owner"])

    response = client.post(f"/boards/{board['id']}/stages", data={"name": "Review"})

    assert response.status_code == 302
    assert stage_names(board["id"]) == ["To Do", "Done", "Review"]
    assert log_entries(board["id"])[-1]["action_type"] == "stage_added"


def test_duplicate_stage_name_shows_error_under_the_field(client, board):
    login(client, board["owner"])
    response = client.post(f"/boards/{board['id']}/stages", data={"name": "done"})
    assert response.status_code == 400
    assert b"already exists" in response.data
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_rename_stage(client, board):
    login(client, board["owner"])
    client.post(f"/boards/{board['id']}/stages/{board['todo']}", data={"name": "Backlog"})
    assert stage_names(board["id"]) == ["Backlog", "Done"]
    assert log_entries(board["id"])[-1]["action_type"] == "stage_renamed"


def test_reorder_moves_stage_left(client, board):
    review = make_stage(board["id"], "Review", 3)
    login(client, board["owner"])
    client.post(f"/boards/{board['id']}/stages/{review}/move", data={"direction": "up"})
    assert stage_names(board["id"]) == ["To Do", "Review", "Done"]


def test_stage_with_tasks_is_not_deleted(client, board):
    make_task(board["todo"], board["owner"])
    login(client, board["owner"])
    response = client.post(f"/boards/{board['id']}/stages/{board['todo']}/delete")
    assert response.status_code == 400
    assert b"Move its 1 task out first" in response.data
    assert stage_names(board["id"]) == ["To Do", "Done"]
