"""Tests for due dates and card aging: FR-14 (Task.isOverdue, isDueSoon, isStale).

Owner: Member D. Dates are passed in as `now`, so results never depend on today's date.
"""
from datetime import datetime

import pytest

from db import get_db
from models.task import Task
from support import make_board, make_stage, make_task, make_user


@pytest.fixture
def board(db):
    owner = make_user("Sara Ahmed")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    done = make_stage(board_id, "Done", 2)      # rightmost = completion stage
    return {"owner": owner, "todo": todo, "done": done}


def task_in(stage_id, owner, due_date=None, last_activity_at=None):
    """Creates a task and sets the columns that make_task does not cover."""
    task_id = make_task(stage_id, owner)
    if due_date:
        get_db().execute("UPDATE tasks SET due_date = ? WHERE task_id = ?", (due_date, task_id))
    if last_activity_at:
        get_db().execute(
            "UPDATE tasks SET last_activity_at = ? WHERE task_id = ?", (last_activity_at, task_id)
        )
    get_db().commit()
    return Task.get(task_id)


# ---------- isOverdue (red card) ----------

def test_task_is_overdue_the_day_after_its_due_date(board):
    task = task_in(board["todo"], board["owner"], due_date="2026-12-01")

    assert task.isOverdue(now=datetime(2026, 12, 2, 0, 0)) is True
    assert task.isOverdue(now=datetime(2026, 12, 1, 18, 0)) is False   # still due today


def test_task_without_due_date_is_never_overdue_or_due_soon(board):
    task = task_in(board["todo"], board["owner"])

    now = datetime(2026, 12, 5, 12, 0)
    assert task.isOverdue(now=now) is False
    assert task.isDueSoon(now=now) is False


# ---------- isDueSoon (amber card) ----------

def test_task_is_due_soon_within_24_hours_only(board):
    soon = task_in(board["todo"], board["owner"], due_date="2026-12-05")
    later = task_in(board["todo"], board["owner"], due_date="2026-12-08")
    now = datetime(2026, 12, 5, 10, 0)

    assert soon.isDueSoon(now=now) is True
    assert later.isDueSoon(now=now) is False
    assert soon.isDueSoon(now=datetime(2026, 12, 6, 9, 0)) is False    # once overdue it is red, not amber


# ---------- isStale (faded card) ----------

def test_task_is_stale_after_the_board_threshold(board):
    task = task_in(board["todo"], board["owner"], last_activity_at="2026-12-01 10:00:00")

    assert task.isStale(5, now=datetime(2026, 12, 6, 10, 0)) is True   # exactly 5 days
    assert task.isStale(5, now=datetime(2026, 12, 5, 10, 0)) is False  # 4 days


# ---------- completion stage rule ----------

def test_tasks_in_the_completion_stage_are_never_overdue_or_stale(board):
    task = task_in(
        board["done"], board["owner"],
        due_date="2026-01-01", last_activity_at="2026-01-01 00:00:00",
    )
    now = datetime(2026, 12, 5, 12, 0)

    assert task.isInCompletionStage() is True
    assert task.isOverdue(now=now) is False
    assert task.isDueSoon(now=now) is False
    assert task.isStale(5, now=now) is False
    