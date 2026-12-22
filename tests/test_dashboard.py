"""Tests for the dashboard page (FR-20).

Owner: jana
"""
from db import get_db, transaction
from models.board import Board
from models.comment import Comment
from models.stage import Stage
from models.task import Task
from models.user import User

EMAIL = "jana@example.com"
PASSWORD = "password123"


def _register(client):
    client.post("/register", data={
        "name": "Jana", "email": EMAIL, "password": PASSWORD, "confirm": PASSWORD,
    })


def _add_board(app, name, archived=False):
    with app.app_context():
        user = User.findByEmail(EMAIL)
        with transaction():
            board = Board.create(name, None, 1, user.user_id)    # template 1 = Basic
            if archived:
                board.archive()


def _add_overdue_task(app):
    """Creates a board with one task assigned to Jana and due in the past."""
    with app.app_context():
        user = User.findByEmail(EMAIL)
        with transaction():
            board = Board.create("Late project", None, 1, user.user_id)
            stage = Stage.forBoard(board.board_id)[0]
            task = Task.create(stage, user.user_id, "Late task")
            task.assign(user)
            get_db().execute(
                "UPDATE tasks SET due_date = ? WHERE task_id = ?",
                ("2020-01-01", task.task_id),
            )
        return board.board_id


def test_guest_sees_the_welcome_page_not_the_dashboard(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Assigned to me" not in response.data


def test_dashboard_shows_the_five_counters(client):
    _register(client)
    response = client.get("/")
    for label in (b"Assigned to me", b"Overdue", b"Due in 7 days", b"Blocked", b"Stale"):
        assert label in response.data


def test_new_user_without_boards_is_asked_to_create_one(client):
    _register(client)
    response = client.get("/")
    assert b"You have no boards yet" in response.data
    assert b"New board" in response.data


def test_dashboard_lists_active_boards_but_not_archived_ones(app, client):
    _register(client)
    _add_board(app, "Active project")
    _add_board(app, "Old project", archived=True)

    response = client.get("/")

    assert b"Active project" in response.data
    assert b"Old project" not in response.data


def test_overdue_counter_link_opens_the_board_with_the_overdue_filter(app, client):
    _register(client)
    board_id = _add_overdue_task(app)

    html = client.get("/").data.decode()

    assert f"/boards/{board_id}?" in html
    assert "assignee=me" in html
    assert "due=overdue" in html


def test_recent_mentions_show_who_wrote_what_and_where(app, client):
    """A mention shows its author, its text and a link to the task (the text used to be blank)."""
    _register(client)
    with app.app_context():
        jana = User.findByEmail(EMAIL)
        with transaction():
            board = Board.create("Website", None, 1, jana.user_id)
            omar = get_db().execute(
                "INSERT INTO users (name, email, password_hash) VALUES ('Omar', 'omar@example.com', 'x')").lastrowid
            get_db().execute(
                "INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, 'member')",
                (board.board_id, omar))
            task = Task.create(Stage.forBoard(board.board_id)[0], jana.user_id, "Write the copy")
            Comment.add(task.task_id, omar, "@Jana please check <b>this</b>")
        task_id = task.task_id

    page = client.get("/").get_data(as_text=True)

    mentions = page.split("Recent mentions")[1]
    assert "Omar" in mentions
    assert "@Jana please check &lt;b&gt;this&lt;/b&gt;" in mentions      # shown, and escaped
    assert "Write the copy" in mentions
    assert f'href="/tasks/{task_id}"' in mentions
