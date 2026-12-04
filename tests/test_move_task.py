"""Tests for moving tasks: FR-13 (move), checked against FR-09 (WIP limit) and FR-11 (Blocked rule).

Follows SD-4 in the Design Document.
"""
import threading

import pytest

from db import get_db
from models.stage import Stage
from models.task import Task
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    review = make_stage(board_id, "Review", 2, wip_limit=2)
    done = make_stage(board_id, "Done", 3)
    task = make_task(todo, owner, title="Fix login bug")
    return {"id": board_id, "owner": owner, "todo": todo, "review": review, "done": done, "task": task}


def move(client, task_id, stage_id, position=0):
    return client.post(f"/tasks/{task_id}/move", json={"stage_id": stage_id, "position": position})


def stage_of(task_id):
    return get_db().execute("SELECT stage_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()[0]


# ---------- Task.moveTo (model) ----------

def test_move_to_puts_task_at_the_given_place_and_resets_its_age(board):
    first = make_task(board["review"], board["owner"], title="A", position=1)
    second = make_task(board["review"], board["owner"], title="B", position=2)
    get_db().execute("UPDATE tasks SET last_activity_at = '2020-01-01 00:00:00' WHERE task_id = ?", (board["task"],))

    task = Task.get(board["task"])
    task.moveTo(Stage.get(board["review"]), position=1)

    assert [t.task_id for t in Task.forStage(board["review"])] == [first, board["task"], second]
    assert task.stage_id == board["review"]
    assert task.last_activity_at != "2020-01-01 00:00:00"      # card age reset (FR-14)


# ---------- the move route (controller) ----------

def test_member_moves_task_and_move_is_logged(client, board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    login(client, member)

    response = move(client, board["task"], board["review"])

    assert response.status_code == 200
    assert response.json["moved"] is True
    assert stage_of(board["task"]) == board["review"]
    counts = {s["stage_id"]: s for s in response.json["stages"]}
    assert counts[board["review"]]["count"] == 1
    assert counts[board["todo"]]["count"] == 0
    assert log_entries(board["id"])[-1] == {
        "action_type": "task_moved",
        "details": 'Moved "Fix login bug" from To Do to Review',
        "task_id": board["task"],
    }


def test_move_into_full_stage_is_refused_with_409(client, board):
    make_task(board["review"], board["owner"], title="A", position=1)
    make_task(board["review"], board["owner"], title="B", position=2)
    login(client, board["owner"])

    response = move(client, board["task"], board["review"])

    assert response.status_code == 409
    assert response.json["message"] == "Review is full (2/2). Move a task out first."
    assert stage_of(board["task"]) == board["todo"]          # task stays
    assert log_entries(board["id"]) == []                     # nothing logged


def test_blocked_task_cannot_enter_the_completion_stage(client, board):
    blocked = make_task(board["todo"], board["owner"], title="Payment API", blocked_reason="waiting for API key")
    login(client, board["owner"])

    response = move(client, blocked, board["done"])

    assert response.status_code == 409
    assert "Blocked" in response.json["message"]
    assert stage_of(blocked) == board["todo"]
    # a Blocked task may still move to a stage that is not the completion stage
    assert move(client, blocked, board["review"]).status_code == 200


def test_viewer_cannot_move_tasks(client, board):
    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)

    response = move(client, board["task"], board["review"])

    assert response.status_code == 403
    assert stage_of(board["task"]) == board["todo"]


def test_non_member_and_logged_out_user_cannot_move_tasks(client, board):
    assert move(client, board["task"], board["review"]).status_code == 401
    login(client, make_user("Stranger"))
    assert move(client, board["task"], board["review"]).status_code == 403
    assert stage_of(board["task"]) == board["todo"]


def test_cannot_move_task_to_a_stage_of_another_board(client, board):
    other_stage = make_stage(make_board(board["owner"], name="Other"), "To Do", 1)
    login(client, board["owner"])

    response = move(client, board["task"], other_stage)

    assert response.status_code == 400
    assert stage_of(board["task"]) == board["todo"]


def test_move_to_same_stage_changes_nothing(client, board):
    login(client, board["owner"])
    response = move(client, board["task"], board["todo"])
    assert response.status_code == 200
    assert response.json["moved"] is False
    assert log_entries(board["id"]) == []


def test_move_to_menu_form_redirects_back_to_board(client, board):
    login(client, board["owner"])

    response = client.post(f"/tasks/{board['task']}/move", data={"stage_id": board["review"]})

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/boards/{board['id']}")
    assert stage_of(board["task"]) == board["review"]


def test_archived_board_is_read_only(client, board):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (board["id"],))
    get_db().commit()
    login(client, board["owner"])
    assert move(client, board["task"], board["review"]).status_code == 409
    assert stage_of(board["task"]) == board["todo"]


# ---------- FR-09 / NFR-04: two users race for the last free place ----------

def test_only_one_of_two_simultaneous_moves_gets_the_last_place(app, board):
    """Repeat the race several times: the WIP limit must never be exceeded."""
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    get_db().execute("UPDATE stages SET wip_limit = 1 WHERE stage_id = ?", (board["review"],))
    second_task = make_task(board["todo"], board["owner"], title="Second", position=2)
    get_db().commit()

    for _round in range(10):
        start = threading.Barrier(2)
        results = {}

        def worker(task_id, user_id):
            client = app.test_client()
            login(client, user_id)
            start.wait()
            results[task_id] = move(client, task_id, board["review"]).status_code

        threads = [threading.Thread(target=worker, args=(board["task"], board["owner"])),
                   threading.Thread(target=worker, args=(second_task, member))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert sorted(results.values()) == [200, 409]
        assert Stage.get(board["review"]).taskCount() == 1

        # put the winner back for the next round
        get_db().execute("UPDATE tasks SET stage_id = ? WHERE stage_id = ?", (board["todo"], board["review"]))
        get_db().commit()
