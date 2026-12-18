"""Tests for the DatabaseManager Singleton and BaseRepository (Bonus 1C, 1D).

Owner: Member C
"""
import threading

import pytest

from db import DatabaseManager, get_db, transaction
from models.stage import Stage
from repositories.base import BaseRepository
from support import make_board, make_user


class StageRows(BaseRepository):
    TABLE = "stages"
    ID = "stage_id"
    MODEL = Stage


class PlainRows(BaseRepository):
    TABLE = "stages"
    ID = "stage_id"


# ---------- Singleton ----------

def test_every_call_returns_the_same_manager():
    assert DatabaseManager() is DatabaseManager()
    assert DatabaseManager.instance() is DatabaseManager()


def test_only_one_manager_is_created_when_threads_race():
    seen = []
    start = threading.Barrier(8)

    def worker():
        start.wait()
        seen.append(DatabaseManager())

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len({id(m) for m in seen}) == 1


def test_one_connection_per_request_with_foreign_keys_on(app):
    with app.app_context():
        first = DatabaseManager.instance().connection()
        assert get_db() is first                                  # reused inside the request
        assert first.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with app.app_context():
        assert DatabaseManager.instance().connection() is not first   # a new request gets its own


def test_each_app_uses_its_own_database(tmp_path):
    """The Singleton keeps no settings, so two apps never share data (no global state)."""
    from app import create_app
    from config import TestConfig

    def make(name):
        class Config(TestConfig):
            DATABASE = str(tmp_path / f"{name}.db")
        return create_app(Config)

    first, second = make("first"), make("second")
    with first.app_context():
        make_user("Only In First")
    with second.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_transaction_saves_all_or_nothing(db):
    def board_count():
        return get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0]

    with pytest.raises(RuntimeError):
        with transaction():
            get_db().execute("INSERT INTO boards (name) VALUES ('Half done')")
            raise RuntimeError("failure in the middle")
    assert board_count() == 0                      # rolled back

    with transaction():
        get_db().execute("INSERT INTO boards (name) VALUES ('Saved')")
    assert board_count() == 1                      # committed


# ---------- BaseRepository ----------

def test_insert_get_update_delete(db):
    board = make_board(make_user())
    stage_id = StageRows.insert(board_id=board, name="To Do", position=1)

    stage = StageRows.get(stage_id)
    assert isinstance(stage, Stage) and stage.name == "To Do"

    assert StageRows.update(stage_id, name="Backlog", wip_limit=3) is True
    assert StageRows.get(stage_id).wip_limit == 3
    assert StageRows.update(stage_id) is False                    # nothing to change

    assert StageRows.delete(stage_id) is True
    assert StageRows.get(stage_id) is None
    assert StageRows.delete(stage_id) is False


def test_find_count_and_order(db):
    board = make_board(make_user())
    for position, name in ((2, "Doing"), (1, "To Do"), (3, "Done")):
        StageRows.insert(board_id=board, name=name, position=position, wip_limit=None if name != "Doing" else 2)

    assert [s.name for s in StageRows.find(order_by="position", board_id=board)] == ["To Do", "Doing", "Done"]
    assert [s.name for s in StageRows.find(order_by="position DESC", board_id=board)][0] == "Done"
    assert StageRows.count(board_id=board) == 3
    assert StageRows.count(board_id=board, wip_limit=None) == 2   # None means IS NULL
    assert StageRows.find_one(name="Doing").position == 2
    assert StageRows.find_one(name="Missing") is None


def test_without_a_model_rows_come_back_as_rows(db):
    board = make_board(make_user())
    stage_id = PlainRows.insert(board_id=board, name="To Do", position=1)
    assert PlainRows.get(stage_id)["name"] == "To Do"


@pytest.mark.parametrize("bad", ["name; DROP TABLE users", "name = 1 OR 1", "1name", ""])
def test_unsafe_column_names_are_refused(db, bad):
    with pytest.raises(ValueError):
        StageRows.find(**{bad: "x"})
    with pytest.raises(ValueError):
        StageRows.insert(**{bad: "x"})


def test_unsafe_sort_direction_is_refused(db):
    with pytest.raises(ValueError):
        StageRows.find(order_by="position; DROP TABLE stages")
