"""Tests for task assignment: FR-12 (Task.assign).

Owner: Member D.
"""
import pytest

from db import get_db
from models.task import Task
from support import add_member, make_board, make_stage, make_task, make_user


@pytest.fixture
def board(db):
    owner = make_user("Sara Ahmed")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    task_id = make_task(todo, owner, title="Write report")
    return {"id": board_id, "owner": owner, "task": task_id}


def assignee_of(task_id):
    row = get_db().execute("SELECT assignee_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    return row[0]


def test_owner_and_team_member_can_be_assigned(board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    task = Task.get(board["task"])

    task.assign(member)
    assert assignee_of(board["task"]) == member
    assert task.assignee_id == member

    task.assign(board["owner"])                      # only one assignee at a time
    assert assignee_of(board["task"]) == board["owner"]


def test_non_member_is_rejected_and_task_stays_unchanged(board):
    stranger = make_user("Noor Samir")
    task = Task.get(board["task"])

    with pytest.raises(ValueError):
        task.assign(stranger)

    assert assignee_of(board["task"]) is None


def test_viewer_cannot_be_assigned(board):
    viewer = make_user("Aya Salem")
    add_member(board["id"], viewer, "viewer")
    task = Task.get(board["task"])

    with pytest.raises(ValueError):
        task.assign(viewer)

    assert assignee_of(board["task"]) is None


def test_member_of_another_board_cannot_be_assigned(board):
    outsider = make_user("Omar Fathy")
    make_board(outsider, name="Other board")         # outsider owns a different board
    task = Task.get(board["task"])

    with pytest.raises(ValueError):
        task.assign(outsider)


def test_assigning_none_clears_the_assignee_and_resets_card_age(board):
    task = Task.get(board["task"])
    task.assign(board["owner"])
    get_db().execute(
        "UPDATE tasks SET last_activity_at = '2020-01-01 00:00:00' WHERE task_id = ?", (board["task"],)
    )

    task.assign(None)

    assert assignee_of(board["task"]) is None
    assert task.last_activity_at != "2020-01-01 00:00:00"
    