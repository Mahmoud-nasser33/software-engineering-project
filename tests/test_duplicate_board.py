"""Tests for FR-23 duplicate board (Member B, bonus item 2)."""
import pytest

from db import get_db
from models.board import Board
from models.board_membership import BoardMembership
from support import add_member, login, make_board, make_stage, make_task, make_user


@pytest.fixture
def source(db):
    owner, member = make_user("Olga Owner"), make_user("Mona Member")
    board = make_board(owner, "Roadmap")
    add_member(board, member, "member")
    todo = make_stage(board, "To Do", 1, wip_limit=3)
    done = make_stage(board, "Done", 2)
    conn = get_db()
    label = conn.execute("INSERT INTO labels (board_id, name, colour) VALUES (?, 'Bug', '#E53935')", (board,)).lastrowid
    t1 = make_task(todo, owner, "Fix login", 1)
    make_task(done, owner, "Ship v1", 1)
    conn.execute("UPDATE tasks SET assignee_id = ?, priority = 'High', due_date = '2030-01-01' WHERE task_id = ?",
                 (member, t1))
    conn.execute("INSERT INTO task_labels (task_id, label_id) VALUES (?, ?)", (t1, label))
    conn.execute("INSERT INTO checklist_items (task_id, text, is_done, position) VALUES (?, 'step', 1, 1)", (t1,))
    conn.commit()
    return {"owner": owner, "member": member, "board": board}


def copy_of(source, user, tasks=False):
    board = Board.get(source["board"])
    copy = board.duplicate(user, include_tasks=tasks)
    get_db().commit()
    return copy


def test_copy_gets_the_stages_and_wip_limits_in_order(db, source):
    copy = copy_of(source, source["owner"])
    rows = db.execute("SELECT name, position, wip_limit FROM stages WHERE board_id = ? ORDER BY position",
                      (copy.board_id,)).fetchall()
    assert [tuple(r) for r in rows] == [("To Do", 1, 3), ("Done", 2, None)]
    assert copy.name == "Copy of Roadmap" and not copy.is_archived


def test_the_person_who_duplicates_becomes_the_only_owner(db, source):
    copy = copy_of(source, source["member"])
    members = BoardMembership.members(copy.board_id)
    assert [(m.user_id, m.role) for m in members] == [(source["member"], "owner")]


def test_labels_are_copied_but_tasks_only_when_asked(db, source):
    copy = copy_of(source, source["owner"])
    label = db.execute("SELECT name, colour FROM labels WHERE board_id = ?", (copy.board_id,)).fetchone()
    assert (label["name"], label["colour"]) == ("Bug", "#E53935")
    count = db.execute("SELECT COUNT(*) FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE s.board_id = ?",
                       (copy.board_id,)).fetchone()[0]
    assert count == 0


def test_tasks_are_copied_with_checklist_and_labels_but_without_assignee(db, source):
    copy = copy_of(source, source["owner"], tasks=True)
    rows = db.execute(
        "SELECT t.* FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE s.board_id = ? ORDER BY t.title",
        (copy.board_id,)).fetchall()
    assert [r["title"] for r in rows] == ["Fix login", "Ship v1"]
    fix = rows[0]
    assert fix["assignee_id"] is None and fix["priority"] == "High" and str(fix["due_date"]) == "2030-01-01"
    assert db.execute("SELECT COUNT(*) FROM checklist_items WHERE task_id = ?", (fix["task_id"],)).fetchone()[0] == 1
    label = db.execute("SELECT l.board_id FROM task_labels tl JOIN labels l ON l.label_id = tl.label_id "
                       "WHERE tl.task_id = ?", (fix["task_id"],)).fetchone()
    assert label["board_id"] == copy.board_id          # linked to the copy's own label, not the original


def test_the_original_board_is_not_changed(db, source):
    copy_of(source, source["owner"], tasks=True)
    assert db.execute("SELECT COUNT(*) FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE s.board_id = ?",
                      (source["board"],)).fetchone()[0] == 2
    assert len(BoardMembership.members(source["board"])) == 2


def test_long_names_are_cut_to_the_limit(db, source):
    get_db().execute("UPDATE boards SET name = ? WHERE board_id = ?", ("x" * 60, source["board"]))
    copy = copy_of(source, source["owner"])
    assert len(copy.name) <= 60


def test_archived_boards_can_be_copied_and_the_copy_is_active(db, source):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (source["board"],))
    assert copy_of(source, source["owner"]).is_archived == 0


def test_route_duplicates_and_logs_it(client, source):
    login(client, source["member"])
    reply = client.post(f"/boards/{source['board']}/duplicate", data={"include_tasks": "1"}, follow_redirects=True)
    assert reply.status_code == 200 and b"Copy of Roadmap" in reply.data and b"You are its Owner" in reply.data
    new_id = get_db().execute("SELECT MAX(board_id) FROM boards").fetchone()[0]
    assert BoardMembership.find(new_id, source["member"]).role == "owner"
    logged = get_db().execute("SELECT action_type FROM activity_log WHERE board_id = ?", (new_id,)).fetchone()
    assert logged[0] == "board_created"


def test_a_viewer_may_copy_but_a_stranger_may_not(client, source):
    viewer, stranger = make_user("Vic Viewer"), make_user("Sam Stranger")
    add_member(source["board"], viewer, "viewer")
    login(client, stranger)
    assert client.post(f"/boards/{source['board']}/duplicate").status_code == 403
    login(client, viewer)
    assert client.post(f"/boards/{source['board']}/duplicate").status_code == 302


def test_a_failure_halfway_leaves_no_half_copied_board(client, source, monkeypatch):
    client.application.config["PROPAGATE_EXCEPTIONS"] = False
    from models.activity_log import ActivityLog

    def crash(*_a, **_k):
        raise RuntimeError("log failed")

    monkeypatch.setattr(ActivityLog, "record", classmethod(crash))
    login(client, source["owner"])
    assert client.post(f"/boards/{source['board']}/duplicate", data={"include_tasks": "1"}).status_code == 500
    assert get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 1
