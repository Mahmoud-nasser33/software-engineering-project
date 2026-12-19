"""Tests for FR-18: search, filter and sort tasks inside the open board (UC-17).

Owner: Member C
"""
import os
from datetime import date, datetime

import pytest

from db import get_db
from models.board import Board
from models.stage import Stage
from models.task_search import TaskSearch
from support import add_member, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)

TODAY = date(2026, 12, 18)
NOW = datetime(2026, 12, 18, 12, 0, 0)


def set_task(task_id, **columns):
    names = ", ".join(f"{name} = ?" for name in columns)
    get_db().execute(f"UPDATE tasks SET {names} WHERE task_id = ?", (*columns.values(), task_id))
    get_db().commit()


def add_label(board_id, task_id, name, colour="#E53935"):
    conn = get_db()
    row = conn.execute("SELECT label_id FROM labels WHERE board_id = ? AND name = ?", (board_id, name)).fetchone()
    label_id = row[0] if row else conn.execute(
        "INSERT INTO labels (board_id, name, colour) VALUES (?, ?, ?)", (board_id, name, colour)
    ).lastrowid
    conn.execute("INSERT INTO task_labels (task_id, label_id) VALUES (?, ?)", (task_id, label_id))
    conn.commit()
    return label_id


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    member = make_user("Ali Hassan")
    board_id = make_board(owner)
    add_member(board_id, member, "member")
    todo = make_stage(board_id, "To Do", 1, wip_limit=5)
    doing = make_stage(board_id, "Doing", 2)
    done = make_stage(board_id, "Done", 3)

    login_bug = make_task(todo, owner, title="Fix LOGIN bug", position=1)
    report = make_task(todo, owner, title="Write report", position=2)
    slides = make_task(todo, owner, title="Prepare slides", position=3)
    api = make_task(doing, owner, title="Build API", position=1)
    shipped = make_task(done, owner, title="Ship v1", position=1)

    set_task(login_bug, priority="High", assignee_id=member, due_date="2026-12-10",
             description="Users cannot sign in on mobile")
    set_task(report, priority="Low", assignee_id=owner, due_date="2026-12-20",
             description="Final report about the login page")
    set_task(slides, priority="Medium", last_activity_at="2026-12-01 09:00:00")
    set_task(api, priority="High", is_blocked=1, blocked_reason="Waiting for keys", due_date="2026-12-24")
    set_task(shipped, due_date="2026-12-01", last_activity_at="2026-11-01 09:00:00")

    return {"id": board_id, "owner": owner, "member": member, "todo": todo, "doing": doing, "done": done,
            "login_bug": login_bug, "report": report, "slides": slides, "api": api, "shipped": shipped}


def titles(search, board, stage_key):
    stage = Stage.get(board[stage_key])
    is_last = stage_key == "done"
    stale_days = Board.get(board["id"]).stale_after_days
    return [t.title for t in search.tasksFor(stage, stale_days, is_completion_stage=is_last, today=TODAY, now=NOW)]


# ---------- TaskSearch (model) ----------

def test_keyword_matches_title_and_description_ignoring_case(board):
    search = TaskSearch({"q": "login"})
    assert titles(search, board, "todo") == ["Fix LOGIN bug", "Write report"]


def test_keyword_with_like_wildcards_is_matched_literally(board):
    assert titles(TaskSearch({"q": "%"}), board, "todo") == []
    assert titles(TaskSearch({"q": "_"}), board, "todo") == []


def test_filters_by_assignee_me_and_unassigned(board):
    assert titles(TaskSearch({"assignee": "me"}, user_id=board["member"]), board, "todo") == ["Fix LOGIN bug"]
    assert titles(TaskSearch({"assignee": "none"}), board, "todo") == ["Prepare slides"]
    assert titles(TaskSearch({"assignee": str(board["owner"])}), board, "todo") == ["Write report"]


def test_filters_by_label(board):
    bug = add_label(board["id"], board["login_bug"], "Bug")
    add_label(board["id"], board["api"], "Backend")
    assert titles(TaskSearch({"label": str(bug)}), board, "todo") == ["Fix LOGIN bug"]
    assert titles(TaskSearch({"label": str(bug)}), board, "doing") == []


def test_filters_by_priority_and_blocked(board):
    assert titles(TaskSearch({"priority": "high"}), board, "todo") == ["Fix LOGIN bug"]
    assert titles(TaskSearch({"status": "blocked"}), board, "doing") == ["Build API"]
    assert titles(TaskSearch({"status": "blocked"}), board, "todo") == []


def test_due_date_filters_follow_the_card_colour_rules(board):
    assert titles(TaskSearch({"due": "overdue"}), board, "todo") == ["Fix LOGIN bug"]
    assert titles(TaskSearch({"due": "week"}), board, "todo") == ["Write report"]
    assert titles(TaskSearch({"due": "week"}), board, "doing") == ["Build API"]
    assert titles(TaskSearch({"due": "none"}), board, "todo") == ["Prepare slides"]
    # a task in the completion stage is never overdue or stale (FR-14)
    assert titles(TaskSearch({"due": "overdue"}), board, "done") == []
    assert titles(TaskSearch({"status": "stale"}), board, "done") == []


def test_stale_filter_uses_the_board_threshold(board):
    # default threshold is 5 days; "Prepare slides" has had no activity since 1 December
    assert titles(TaskSearch({"status": "stale"}), board, "todo") == ["Prepare slides"]


def test_filters_combine(board):
    search = TaskSearch({"q": "report", "priority": "High"})
    assert titles(search, board, "todo") == []
    search = TaskSearch({"q": "login", "priority": "Low"})
    assert titles(search, board, "todo") == ["Write report"]


def test_sort_orders_tasks_inside_each_stage(board):
    by_priority = ["Fix LOGIN bug", "Prepare slides", "Write report"]
    by_due_date = ["Fix LOGIN bug", "Write report", "Prepare slides"]   # no due date goes last
    by_title = ["Fix LOGIN bug", "Prepare slides", "Write report"]
    assert titles(TaskSearch({"sort": "priority"}), board, "todo") == by_priority
    assert titles(TaskSearch({"sort": "due"}), board, "todo") == by_due_date
    assert titles(TaskSearch({"sort": "title"}), board, "todo") == by_title


def test_invalid_values_are_ignored(board):
    search = TaskSearch({"assignee": "abc", "label": "-3", "priority": "Urgent", "due": "yesterday",
                         "status": "lost", "sort": "random"})
    assert not search.is_changed
    assert search.query_args() == {}
    assert titles(search, board, "todo") == ["Fix LOGIN bug", "Write report", "Prepare slides"]


def test_search_never_returns_tasks_of_another_board(board):
    other_owner = make_user("Sara Nabil")
    other_board = make_board(other_owner, name="Other")
    other_stage = make_stage(other_board, "To Do", 1)
    make_task(other_stage, other_owner, title="Fix login on other board")
    assert titles(TaskSearch({"q": "login"}), board, "todo") == ["Fix LOGIN bug", "Write report"]


# ---------- Board View route (controller + template) ----------

def test_board_view_shows_only_matching_cards_but_real_wip_totals(client, board):
    login(client, board["owner"])
    page = client.get(f"/boards/{board['id']}?q=login").get_data(as_text=True)

    assert "Fix LOGIN bug" in page and "Write report" in page
    assert "Prepare slides" not in page and "Build API" not in page
    assert "3/5" in page                            # real count of To Do, not the 2 shown
    assert "Showing 2 of 5 tasks" in page
    assert "No matching tasks" in page              # Doing and Done have no match
    assert 'draggable="true"' not in page           # drag and drop is off while filtering


def test_board_view_without_filters_is_unchanged(client, board):
    login(client, board["owner"])
    page = client.get(f"/boards/{board['id']}").get_data(as_text=True)

    for title in ("Fix LOGIN bug", "Write report", "Prepare slides", "Build API", "Ship v1"):
        assert title in page
    assert "Clear filters" not in page
    assert 'draggable="true"' in page


def test_viewer_can_search_and_filters_stay_in_the_form(client, board):
    viewer = make_user("Omar Fathy")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)

    response = client.get(f"/boards/{board['id']}?priority=High&sort=due")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert '<option value="High" selected>' in page
    assert '<option value="due" selected>' in page
    assert "Clear filters" in page


def test_board_search_needs_membership(client, board):
    stranger = make_user("Hany Samir")
    login(client, stranger)
    assert client.get(f"/boards/{board['id']}?q=login").status_code == 403


def test_move_menu_returns_to_the_filtered_board(client, board):
    login(client, board["owner"])
    response = client.post(f"/tasks/{board['report']}/move",
                           data={"stage_id": board["doing"], "return_q": "login", "return_priority": "Low",
                                 "return_sort": "bogus", "return_evil": "x"})

    assert response.status_code == 302
    location = response.headers["Location"]
    assert location.startswith(f"/boards/{board['id']}?")
    assert "q=login" in location and "priority=Low" in location
    assert "sort" not in location and "evil" not in location


def test_stylesheet_keeps_the_filter_bar_layout():
    """FR-18: the filter bar is a grid of fields; a merge once dropped these rules by accident."""
    css_path = os.path.join(os.path.dirname(__file__), os.pardir, "src", "static", "css", "style.css")
    with open(css_path, encoding="utf-8") as f:
        css = f.read()
    assert ".filter-bar {" in css and ".filter-summary" in css
