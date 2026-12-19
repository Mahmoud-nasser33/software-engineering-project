"""Tests for TaskRepository (Bonus 1C). Owner: Member C, D."""
from models.task import Task
from repositories.task_repository import TaskRepository
from support import add_member, make_board, make_stage, make_task, make_user


def _setup(db):
    owner = make_user("Sara Ahmed")
    board = make_board(owner)
    first = make_stage(board, "To Do", 1)
    last = make_stage(board, "Done", 2)
    return owner, board, first, last


def test_tasks_come_back_as_models_top_to_bottom(db):
    owner, _board, first, _last = _setup(db)
    b = make_task(first, owner, title="B", position=2)
    a = make_task(first, owner, title="A", position=1)
    tasks = TaskRepository.for_stage(first)
    assert [type(t) for t in tasks] == [Task, Task]
    assert [t.task_id for t in tasks] == [a, b]
    assert TaskRepository.other_ids_in_stage(first, a) == [b]


def test_positions_and_placing_in_a_stage(db):
    owner, _board, first, last = _setup(db)
    a = make_task(first, owner, title="A", position=1)
    b = make_task(first, owner, title="B", position=2)
    TaskRepository.set_positions([b, a])
    assert [t.task_id for t in TaskRepository.for_stage(first)] == [b, a]
    TaskRepository.place_in_stage(a, last)
    assert TaskRepository.get(a).stage_id == last


def test_role_assignable_users_and_completion_stage(db):
    owner, board, first, last = _setup(db)
    viewer = make_user("Vic Viewer")
    add_member(board, viewer, "viewer")
    assert TaskRepository.role_in_board_of_stage(first, owner) == "owner"
    assert TaskRepository.role_in_board_of_stage(first, viewer) == "viewer"
    assert TaskRepository.role_in_board_of_stage(first, make_user("Stranger")) is None
    assert [u["name"] for u in TaskRepository.assignable_users(first)] == ["Sara Ahmed"]
    assert TaskRepository.is_in_completion_stage(last) and not TaskRepository.is_in_completion_stage(first)


def test_touch_keeps_the_edit_stamp_and_unassign_counts(db):
    owner, board, first, _last = _setup(db)
    task = make_task(first, owner, title="A")
    db.execute("UPDATE tasks SET updated_at = '2000-01-01 00:00:00', "
               "last_activity_at = '2000-01-01 00:00:00' WHERE task_id = ?", (task,))
    TaskRepository.touch(task)
    stored = TaskRepository.get(task)
    assert str(stored.updated_at).startswith("2000-01-01")
    assert not str(stored.last_activity_at).startswith("2000-01-01")
    TaskRepository.set_assignee(task, owner)
    assert TaskRepository.unassign_member(board, owner) == 1
    assert TaskRepository.get(task).assignee_id is None
