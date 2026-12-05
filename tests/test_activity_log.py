"""Tests for the activity log: FR-19 (Member B)."""
import sqlite3

import pytest

from db import get_db
from models.activity_log import ActivityLog
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user


@pytest.fixture
def board(db):
    owner, viewer = make_user("Mona Adel"), make_user("Sara Nabil")
    board_id = make_board(owner)
    add_member(board_id, viewer, "viewer")
    return {"id": board_id, "owner": owner, "viewer": viewer}


def record(board_id, user_id, kind="task_created", details="Created a task", task_id=None):
    ActivityLog.record(board_id, user_id, kind, details, task_id)
    get_db().commit()


# ---------- model ----------

def test_record_stores_who_what_and_when(board):
    record(board["id"], board["owner"], "task_created", 'Created "Fix bug"')
    entry = ActivityLog.forBoard(board["id"])[0]
    assert (entry.user_name, entry.action_type, entry.details) == ("Mona Adel", "task_created", 'Created "Fix bug"')
    assert entry.timestamp


def test_entries_come_newest_first(board):
    for number in range(1, 4):                      # same second: log_id keeps the real order
        record(board["id"], board["owner"], details=f"step {number}")
    assert [e.details for e in ActivityLog.forBoard(board["id"])] == ["step 3", "step 2", "step 1"]


def test_only_this_boards_entries_are_returned(board):
    other = make_board(board["owner"], name="Other board")
    record(board["id"], board["owner"], details="mine")
    record(other, board["owner"], details="theirs")
    assert [e.details for e in ActivityLog.forBoard(board["id"])] == ["mine"]


def test_filter_by_member_and_by_action_type(board):
    record(board["id"], board["owner"], "task_created", "a")
    record(board["id"], board["viewer"], "task_moved", "b")
    record(board["id"], board["owner"], "task_moved", "c")

    assert [e.details for e in ActivityLog.forBoard(board["id"], user_id=board["owner"])] == ["c", "a"]
    assert [e.details for e in ActivityLog.forBoard(board["id"], action_type="task_moved")] == ["c", "b"]
    assert [e.details for e in ActivityLog.forBoard(board["id"], board["owner"], "task_moved")] == ["c"]
    assert ActivityLog.countForBoard(board["id"], action_type="task_moved") == 2
    assert ActivityLog.actionTypes(board["id"]) == ["task_created", "task_moved"]
    assert [p["name"] for p in ActivityLog.people(board["id"])] == ["Mona Adel", "Sara Nabil"]


def test_the_limit_returns_only_the_newest_entries(board):
    for number in range(60):
        ActivityLog.record(board["id"], board["owner"], "x", f"entry {number}")
    get_db().commit()
    entries = ActivityLog.forBoard(board["id"], limit=50)
    assert len(entries) == 50 and entries[0].details == "entry 59"
    assert ActivityLog.countForBoard(board["id"]) == 60


# ---------- append-only (SRS: nobody can edit or delete an entry) ----------

def test_an_entry_cannot_be_edited(board):
    record(board["id"], board["owner"])
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        get_db().execute("UPDATE activity_log SET details = 'changed'")


def test_an_entry_cannot_be_deleted(board):
    record(board["id"], board["owner"])
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        get_db().execute("DELETE FROM activity_log")


def test_entries_remain_after_their_task_is_deleted(board):
    stage = make_stage(board["id"], "To Do", 1)
    task_id = make_task(stage, board["owner"], title="Old task")
    record(board["id"], board["owner"], "task_created", 'Created "Old task"', task_id)

    get_db().execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))
    get_db().commit()

    entry = log_entries(board["id"])[0]
    assert entry["task_id"] is None and "Old task" in entry["details"]


# ---------- the page ----------

def test_a_viewer_can_read_the_log(client, board):
    record(board["id"], board["owner"], "task_created", 'Created "Visible entry"')
    login(client, board["viewer"])
    response = client.get(f"/boards/{board['id']}/activity")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Visible entry" in page and "Mona Adel" in page


def test_a_stranger_cannot_read_the_log(client, board):
    login(client, make_user("Outsider", "out@example.com"))
    assert client.get(f"/boards/{board['id']}/activity").status_code == 403


def test_guest_is_sent_to_login(client, board):
    response = client.get(f"/boards/{board['id']}/activity")
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_empty_log_shows_the_nothing_happened_message(client, board):
    login(client, board["owner"])
    page = client.get(f"/boards/{board['id']}/activity").get_data(as_text=True)
    assert "Nothing has happened on this board yet." in page


def test_a_filter_without_matches_shows_the_no_match_message(client, board):
    record(board["id"], board["owner"], "task_created")
    login(client, board["owner"])
    page = client.get(f"/boards/{board['id']}/activity?action=task_blocked").get_data(as_text=True)
    assert "No entries match these filters." in page


def test_the_page_filters_by_member(client, board):
    record(board["id"], board["owner"], details="by the owner")
    record(board["id"], board["viewer"], details="by the viewer")
    login(client, board["owner"])
    page = client.get(f"/boards/{board['id']}/activity?user={board['viewer']}").get_data(as_text=True)
    assert "by the viewer" in page and "by the owner" not in page


def test_load_more_appears_only_when_there_are_older_entries(client, board):
    for number in range(55):
        ActivityLog.record(board["id"], board["owner"], "x", f"entry {number}")
    get_db().commit()
    login(client, board["owner"])

    first = client.get(f"/boards/{board['id']}/activity").get_data(as_text=True)
    assert "Load more" in first and "entry 54" in first and "entry 4<" not in first
    everything = client.get(f"/boards/{board['id']}/activity?limit=100").get_data(as_text=True)
    assert "Load more" not in everything and "entry 0<" in everything


def test_the_board_actions_of_other_features_show_up_in_the_log(client, board):
    stage = make_stage(board["id"], "To Do", 1)
    login(client, board["owner"])
    client.post("/tasks", data={"stage_id": stage, "title": "Logged task"})
    page = client.get(f"/boards/{board['id']}/activity").get_data(as_text=True)
    assert "Logged task" in page and "Task created" in page
