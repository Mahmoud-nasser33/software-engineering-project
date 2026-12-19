"""Tests for LabelRepository (Bonus 1C). Owner: Member D."""
from models.label import Label
from repositories.label_repository import LabelRepository
from support import make_board, make_stage, make_task, make_user


def _setup(db):
    owner = make_user()
    board = make_board(owner)
    task = make_task(make_stage(board, "To Do", 1), owner)
    return board, task


def test_labels_come_back_as_models_a_to_z_and_found_ignoring_case(db):
    board, _task = _setup(db)
    LabelRepository.insert(board_id=board, name="Zeta", colour="#111111")
    LabelRepository.insert(board_id=board, name="alpha", colour="#222222")
    labels = LabelRepository.for_board(board)
    assert [type(x) for x in labels] == [Label, Label]
    assert [x.name for x in labels] == ["alpha", "Zeta"]
    assert LabelRepository.find_by_name(board, "ALPHA").name == "alpha"
    assert LabelRepository.find_by_name(board, "missing") is None


def test_attach_detach_and_for_tasks(db):
    board, task = _setup(db)
    label = LabelRepository.insert(board_id=board, name="Bug", colour="#E53935")
    assert LabelRepository.board_of_task(task) == board
    assert LabelRepository.attach(task, label) is True
    assert LabelRepository.attach(task, label) is False          # already attached
    assert LabelRepository.for_tasks([task, 9999]) == {
        task: [{"label_id": label, "name": "Bug", "colour": "#E53935"}]
    }
    assert LabelRepository.detach(task, label) is True
    assert LabelRepository.for_tasks([task]) == {}
    assert LabelRepository.for_tasks([]) == {}
