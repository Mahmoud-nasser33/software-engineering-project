"""FR-26 export a board as CSV (Member A, bonus 2)."""
import csv
import io

import pytest

from db import get_db
from support import add_member, login, make_board, make_stage, make_task, make_user


@pytest.fixture
def board(app):
    with app.app_context():
        owner = make_user("Owen Owner")
        viewer = make_user("Vera Viewer")
        stranger = make_user("Sam Stranger")
        board_id = make_board(owner, name="Launch Plan")
        add_member(board_id, viewer, role="viewer")
        todo = make_stage(board_id, "To Do", 1)
        done = make_stage(board_id, "Done", 2)
        fix = make_task(todo, owner, title="Fix login bug")
        make_task(todo, owner, title="=HYPERLINK(\"http://evil\")", position=2)
        make_task(done, owner, title="Write README")
        db = get_db()
        db.execute("UPDATE tasks SET assignee_id = ?, priority = 'High', due_date = '2027-01-10' WHERE task_id = ?",
                   (owner, fix))
        label = db.execute("INSERT INTO labels (board_id, name, colour) VALUES (?, 'Bug', '#ff0000')",
                           (board_id,)).lastrowid
        db.execute("INSERT INTO task_labels (task_id, label_id) VALUES (?, ?)", (fix, label))
        db.execute("INSERT INTO checklist_items (task_id, text, is_done, position) VALUES (?, 'a', 1, 1)", (fix,))
        db.execute("INSERT INTO checklist_items (task_id, text, is_done, position) VALUES (?, 'b', 0, 2)", (fix,))
        db.commit()
    return {"id": board_id, "owner": owner, "viewer": viewer, "stranger": stranger}


def rows(response):
    return list(csv.reader(io.StringIO(response.get_data(as_text=True).lstrip("\ufeff"))))


def test_export_lists_every_task_in_board_order(client, board):
    login(client, board["owner"])
    response = client.get(f"/boards/{board['id']}/export.csv")
    assert response.status_code == 200 and response.mimetype == "text/csv"
    assert 'filename="Launch-Plan-tasks.csv"' in response.headers["Content-Disposition"]
    table = rows(response)
    assert table[0][:5] == ["Stage", "Title", "Description", "Priority", "Assignee"]
    assert [(r[0], r[1]) for r in table[1:]] == [
        ("To Do", "Fix login bug"), ("To Do", "'=HYPERLINK(\"http://evil\")"), ("Done", "Write README")]
    fix = table[1]
    assert fix[3:6] == ["High", "Owen Owner", "2027-01-10"]
    assert fix[8:10] == ["Bug", "1/2"] and fix[6] == "No"


def test_export_uses_the_board_view_filters(client, board):
    login(client, board["owner"])
    table = rows(client.get(f"/boards/{board['id']}/export.csv?q=login"))
    assert [r[1] for r in table[1:]] == ["Fix login bug"]
    assert b"export.csv?q=login" in client.get(f"/boards/{board['id']}?q=login").data


def test_a_viewer_may_export_but_a_stranger_or_guest_may_not(app, board):
    viewer, stranger, guest = app.test_client(), app.test_client(), app.test_client()
    login(viewer, board["viewer"])
    login(stranger, board["stranger"])
    assert viewer.get(f"/boards/{board['id']}/export.csv").status_code == 200
    assert stranger.get(f"/boards/{board['id']}/export.csv").status_code == 403
    assert guest.get(f"/boards/{board['id']}/export.csv").status_code == 302
    assert viewer.get("/boards/999/export.csv").status_code == 404


def test_formula_cells_are_neutralised():
    from models.board_export import _safe
    assert _safe("=1+1") == "'=1+1" and _safe("@cmd") == "'@cmd" and _safe("plain") == "plain"
    assert _safe(None) == ""
