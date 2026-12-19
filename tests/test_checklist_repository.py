"""Tests for ChecklistRepository (Bonus 1C). Owner: Member D."""
from models.checklist_item import ChecklistItem
from repositories.checklist_repository import ChecklistRepository
from support import make_board, make_stage, make_task, make_user


def _task(db):
    owner = make_user()
    stage = make_stage(make_board(owner), "To Do", 1)
    return make_task(stage, owner)


def test_items_come_back_as_models_in_order(db):
    task = _task(db)
    second = ChecklistRepository.insert(task_id=task, text="second", position=2)
    first = ChecklistRepository.insert(task_id=task, text="first", position=1)
    items = ChecklistRepository.for_task(task)
    assert [type(i) for i in items] == [ChecklistItem, ChecklistItem]
    assert [i.item_id for i in items] == [first, second]
    assert ChecklistRepository.next_position(task) == 3


def test_toggle_flips_and_progress_counts(db):
    task = _task(db)
    item = ChecklistRepository.insert(task_id=task, text="a", position=1)
    ChecklistRepository.insert(task_id=task, text="b", position=2)
    assert ChecklistRepository.toggle(item) == 1
    assert ChecklistRepository.progress(task) == (1, 2)
    assert ChecklistRepository.toggle(item) == 0
    assert ChecklistRepository.progress(task) == (0, 2)


def test_progress_for_tasks_uses_one_grouped_query(db):
    task = _task(db)
    ChecklistRepository.insert(task_id=task, text="a", position=1)
    assert ChecklistRepository.progress_for_tasks([task, 9999]) == {task: (0, 1)}
    assert ChecklistRepository.progress_for_tasks([]) == {}
