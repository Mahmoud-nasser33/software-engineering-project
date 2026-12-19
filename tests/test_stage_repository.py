"""Tests for StageRepository and TaskQueryRepository (Bonus 1C).

Owner: Member C
"""
from models.board import Board
from models.stage import Stage
from models.task import Task
from repositories.base import BaseRepository
from repositories.stage_repository import StageRepository
from repositories.task_filters import KeywordFilter, TitleSort
from repositories.task_query_repository import TaskQueryRepository
from support import make_board, make_stage, make_task, make_user


def test_stage_rows_come_back_as_stage_models_left_to_right(db):
    board = make_board(make_user())
    make_stage(board, "Done", 3)
    make_stage(board, "To Do", 1)
    stages = StageRepository.for_board(board)
    assert [type(s) for s in stages] == [Stage, Stage]
    assert [s.name for s in stages] == ["To Do", "Done"]


def test_name_taken_ignores_case_and_the_stage_itself(db):
    board = make_board(make_user())
    stage_id = make_stage(board, "Review", 1)
    assert StageRepository.name_taken(board, "REVIEW")
    assert not StageRepository.name_taken(board, "Review", ignore_stage_id=stage_id)
    assert not StageRepository.name_taken(make_board(make_user("Other Owner")), "Review")


def test_positions_counts_and_completion_stage(db):
    owner = make_user()
    board = make_board(owner)
    first, second = make_stage(board, "To Do", 1), make_stage(board, "Done", 2)
    make_task(first, owner)
    assert StageRepository.next_position(board) == 3
    assert StageRepository.task_count(first) == 1 and StageRepository.task_count(second) == 0
    assert StageRepository.is_last_of_board(second) and not StageRepository.is_last_of_board(first)

    StageRepository.set_positions([second, first])
    assert [s.stage_id for s in StageRepository.for_board(board)] == [second, first]
    assert StageRepository.is_last_of_board(first)


def test_models_without_their_own_repository_get_a_generic_one(db):
    repo = Board.repository()
    assert issubclass(repo, BaseRepository) and repo.TABLE == "boards"
    assert Board.repository() is repo                               # built once, then reused
    assert Stage.repository() is StageRepository
    board_id = make_board(make_user())
    assert isinstance(Board.get(board_id), Board)


def test_task_query_uses_parameters_for_user_text(db):
    owner = make_user()
    stage = make_stage(make_board(owner), "To Do", 1)
    make_task(stage, owner, title="Normal task")
    hostile = "x' OR '1'='1"
    assert TaskQueryRepository.search_stage(stage, [KeywordFilter(hostile)]) == []
    found = TaskQueryRepository.search_stage(stage, [KeywordFilter("normal")])
    assert [type(t) for t in found] == [Task]


def test_no_sort_strategy_means_board_order(db):
    owner = make_user()
    stage = make_stage(make_board(owner), "To Do", 1)
    a = make_task(stage, owner, title="B first", position=1)
    b = make_task(stage, owner, title="A second", position=2)
    assert [t.task_id for t in TaskQueryRepository.search_stage(stage)] == [a, b]
    assert [t.task_id for t in TaskQueryRepository.search_stage(stage, sort=TitleSort())] == [b, a]
