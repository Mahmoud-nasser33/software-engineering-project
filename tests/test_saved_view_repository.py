"""Tests for SavedViewRepository (Bonus 1C, FR-24). Owner: Member D."""
import sqlite3

import pytest

from repositories.saved_view_repository import SavedViewRepository
from support import make_board, make_user


def _setup(db):
    owner = make_user("Sara Ahmed")
    other = make_user("Ali Hassan")
    return owner, other, make_board(owner)


def test_views_are_listed_a_to_z_and_only_for_their_owner(db):
    owner, other, board = _setup(db)
    SavedViewRepository.insert(user_id=owner, board_id=board, name="zeta", query_string="q=a")
    SavedViewRepository.insert(user_id=owner, board_id=board, name="Alpha", query_string="q=b")
    assert [v["name"] for v in SavedViewRepository.for_user(owner, board)] == ["Alpha", "zeta"]
    assert SavedViewRepository.for_user(other, board) == []


def test_other_users_cannot_find_rename_or_delete_a_view(db):
    owner, other, board = _setup(db)
    view = SavedViewRepository.insert(user_id=owner, board_id=board, name="Mine", query_string="q=x")
    assert SavedViewRepository.find_own(view, other, board) is None
    assert SavedViewRepository.rename_own(view, other, board, "Stolen") is False
    assert SavedViewRepository.delete_own(view, other, board) is False
    assert SavedViewRepository.find_own(view, owner, board)["name"] == "Mine"


def test_rename_delete_and_duplicate_names_ignoring_case(db):
    owner, _other, board = _setup(db)
    first = SavedViewRepository.insert(user_id=owner, board_id=board, name="Urgent", query_string="")
    second = SavedViewRepository.insert(user_id=owner, board_id=board, name="Later", query_string="")
    with pytest.raises(sqlite3.IntegrityError):
        SavedViewRepository.insert(user_id=owner, board_id=board, name="URGENT", query_string="")
    with pytest.raises(sqlite3.IntegrityError):
        SavedViewRepository.rename_own(second, owner, board, "urgent")
    assert SavedViewRepository.rename_own(first, owner, board, "Now") is True
    assert SavedViewRepository.delete_own(first, owner, board) is True
    assert SavedViewRepository.find_own(first, owner, board) is None
