"""Tests for the Board Settings stage routes and the Board View page (FR-08, FR-09)."""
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
    assert b"Stages and WIP limits" in response.data


@pytest.mark.parametrize("role", ["member", "viewer"])
def test_only_the_owner_can_manage_stages(client, board, role):
    user = make_user("Ali Hassan")
    add_member(board["id"], user, role)
    login(client, user)

    assert client.get(f"/boards/{board['id']}/settings").status_code == 403
    assert client.post(f"/boards/{board['id']}/stages", data={"name": "Review"}).status_code == 403
    assert client.post(f"/boards/{board['id']}/stages/{board['todo']}/delete").status_code == 403
    assert stage_names(board["id"]) == ["To Do", "Done"]


def test_owner_adds_stage_with_wip_limit(client, board):
    login(client, board["owner"])

    response = client.post(f"/boards/{board['id']}/stages", data={"name": "Review", "wip_limit": "2"})

    assert response.status_code == 302
    assert stage_names(board["id"]) == ["To Do", "Done", "Review"]
    assert Stage.forBoard(board["id"])[-1].wip_limit == 2
    assert log_entries(board["id"])[-1]["action_type"] == "stage_added"


def test_duplicate_stage_name_shows_error_under_the_field(client, board):
    login(client, board["owner"])
    response = client.post(f"/boards/{board['id']}/stages", data={"name": "done", "wip_limit": ""})
    assert response.status_code == 400
    assert b"already exists" in response.data
    assert stage_names(board["id"]) == ["To Do", "Done"]


@pytest.mark.parametrize("bad_limit", ["0", "-1", "abc", "2.5"])
def test_bad_wip_limit_is_rejected(client, board, bad_limit):
    login(client, board["owner"])
    response = client.post(f"/boards/{board['id']}/stages/{board['todo']}",
                           data={"name": "To Do", "wip_limit": bad_limit})
    assert response.status_code == 400
    assert b"positive whole number" in response.data
    assert Stage.get(board["todo"]).wip_limit is None


def test_rename_and_set_limit_together(client, board):
    login(client, board["owner"])
    client.post(f"/boards/{board['id']}/stages/{board['todo']}", data={"name": "Backlog", "wip_limit": "5"})
    stage = Stage.get(board["todo"])
    assert (stage.name, stage.wip_limit) == ("Backlog", 5)
    assert [e["action_type"] for e in log_entries(board["id"])] == ["stage_renamed", "wip_limit_changed"]


def test_limit_below_task_count_warns_but_keeps_tasks(client, board):
    for i in range(3):
        make_task(board["todo"], board["owner"], title=f"Task {i}", position=i)
    login(client, board["owner"])

    response = client.post(f"/boards/{board['id']}/stages/{board['todo']}",
                           data={"name": "To Do", "wip_limit": "2"}, follow_redirects=True)

    assert b"more than its new limit of 2" in response.data
    assert Stage.get(board["todo"]).wip_limit == 2
    assert Stage.get(board["todo"]).taskCount() == 3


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


def test_board_view_shows_stages_wip_counter_and_completion_stage(client, board):
    review = make_stage(board["id"], "Review", 2, wip_limit=1)
    make_stage(board["id"], "Closed", 4)
    make_task(review, board["owner"], title="Profile page")
    login(client, board["owner"])

    page = client.get(f"/boards/{board['id']}").get_data(as_text=True)

    assert "Profile page" in page
    assert "1/1" in page                                 # WIP counter
    assert "WIP limit reached" in page
    assert page.index("Closed") > page.index("Done")     # rightmost stage
    assert page.count("Completion stage") == 1


def test_viewer_sees_board_without_move_controls(client, board):
    make_task(board["todo"], board["owner"])
    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)

    page = client.get(f"/boards/{board['id']}").get_data(as_text=True)

    assert "Fix login bug" in page
    assert "Move to" not in page
    assert 'draggable="true"' not in page
    assert client.get(f"/boards/{board['id']}/settings").status_code == 403
