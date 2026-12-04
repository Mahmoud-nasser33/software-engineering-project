"""Unit tests for the Stage model: FR-08 (customisable stages) and FR-09 (WIP limits)."""
import pytest

from models.stage import Stage
from support import make_board, make_stage, make_task, make_user


@pytest.fixture
def board(db):
    owner = make_user()
    board_id = make_board(owner)
    return {"id": board_id, "owner": owner}


def names(board_id):
    return [s.name for s in Stage.forBoard(board_id)]


# ---------- FR-08: add, rename, reorder, delete ----------

def test_add_stage_goes_to_the_right_end(board):
    Stage.add(board["id"], "To Do")
    Stage.add(board["id"], "Done")
    stages = Stage.forBoard(board["id"])
    assert [s.name for s in stages] == ["To Do", "Done"]
    assert stages[0].position < stages[1].position


def test_add_stage_trims_the_name(board):
    stage = Stage.add(board["id"], "  Review  ")
    assert stage.name == "Review"


@pytest.mark.parametrize("bad_name", ["", "   ", "x" * 41])
def test_add_stage_rejects_empty_or_too_long_name(board, bad_name):
    with pytest.raises(ValueError):
        Stage.add(board["id"], bad_name)
    assert names(board["id"]) == []


def test_stage_names_are_unique_in_a_board_ignoring_case(board):
    Stage.add(board["id"], "Review")
    with pytest.raises(ValueError, match="already exists"):
        Stage.add(board["id"], "review")


def test_same_stage_name_is_allowed_on_another_board(board):
    other_board = make_board(board["owner"], name="Other")
    Stage.add(board["id"], "Review")
    Stage.add(other_board, "Review")      # no error
    assert names(other_board) == ["Review"]


def test_rename_stage(board):
    stage = Stage.add(board["id"], "Doing")
    stage.rename("In Progress")
    assert names(board["id"]) == ["In Progress"]


def test_rename_to_an_existing_name_is_rejected(board):
    Stage.add(board["id"], "To Do")
    stage = Stage.add(board["id"], "Doing")
    with pytest.raises(ValueError, match="already exists"):
        stage.rename("TO DO")
    assert names(board["id"]) == ["To Do", "Doing"]


def test_rename_to_the_same_name_with_new_case_is_allowed(board):
    stage = Stage.add(board["id"], "to do")
    stage.rename("To Do")
    assert names(board["id"]) == ["To Do"]


def test_reorder_changes_the_completion_stage(board):
    todo = Stage.add(board["id"], "To Do")
    done = Stage.add(board["id"], "Done")
    review = Stage.add(board["id"], "Review")
    assert Stage.forBoard(board["id"])[-1].stage_id == review.stage_id

    Stage.reorder(board["id"], [todo.stage_id, review.stage_id, done.stage_id])

    assert names(board["id"]) == ["To Do", "Review", "Done"]
    # the rightmost stage is the completion stage (FR-08)
    assert Stage.forBoard(board["id"])[-1].stage_id == done.stage_id


def test_reorder_must_list_every_stage_of_the_board_once(board):
    a = Stage.add(board["id"], "A")
    b = Stage.add(board["id"], "B")
    other = make_stage(make_board(board["owner"], name="Other"), "X", 1)
    for bad_order in ([a.stage_id], [a.stage_id, a.stage_id], [a.stage_id, other]):
        with pytest.raises(ValueError):
            Stage.reorder(board["id"], bad_order)
    assert [s.stage_id for s in Stage.forBoard(board["id"])] == [a.stage_id, b.stage_id]


def test_delete_empty_stage(board):
    Stage.add(board["id"], "To Do")
    doing = Stage.add(board["id"], "Doing")
    doing.delete()
    assert names(board["id"]) == ["To Do"]


def test_stage_with_tasks_cannot_be_deleted(board):
    Stage.add(board["id"], "To Do")
    doing = Stage.add(board["id"], "Doing")
    make_task(doing.stage_id, board["owner"])
    with pytest.raises(ValueError, match="1 task"):
        doing.delete()
    assert names(board["id"]) == ["To Do", "Doing"]


def test_last_stage_of_a_board_cannot_be_deleted(board):
    only = Stage.add(board["id"], "To Do")
    with pytest.raises(ValueError, match="at least one stage"):
        only.delete()
    assert names(board["id"]) == ["To Do"]


# ---------- FR-09: WIP limits ----------

def test_stage_without_limit_is_never_full(board):
    stage = Stage.add(board["id"], "To Do")
    for i in range(5):
        make_task(stage.stage_id, board["owner"], title=f"Task {i}", position=i)
    assert stage.taskCount() == 5
    assert stage.isFull() is False


def test_stage_is_full_when_count_reaches_the_limit(board):
    stage = Stage.add(board["id"], "Review", wip_limit=2)
    make_task(stage.stage_id, board["owner"], position=1)
    assert stage.isFull() is False
    make_task(stage.stage_id, board["owner"], position=2)
    assert stage.taskCount() == 2
    assert stage.isFull() is True


def test_set_and_clear_wip_limit(board):
    stage = Stage.add(board["id"], "Review")
    stage.setWipLimit(3)
    assert Stage.get(stage.stage_id).wip_limit == 3
    stage.setWipLimit(None)
    assert Stage.get(stage.stage_id).wip_limit is None


@pytest.mark.parametrize("bad_limit", [0, -2, 2.5, "3", True])
def test_wip_limit_must_be_a_positive_whole_number(board, bad_limit):
    stage = Stage.add(board["id"], "Review", wip_limit=4)
    with pytest.raises(ValueError, match="positive whole number"):
        stage.setWipLimit(bad_limit)
    assert Stage.get(stage.stage_id).wip_limit == 4


def test_limit_below_current_count_is_saved_and_tasks_stay(board):
    stage = Stage.add(board["id"], "Review")
    for i in range(3):
        make_task(stage.stage_id, board["owner"], position=i)
    stage.setWipLimit(2)                      # UC-09 3b: warning only, tasks stay
    assert stage.taskCount() == 3
    assert stage.isFull() is True
