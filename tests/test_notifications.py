"""FR-22 notifications (Member A, bonus 2).

People register, log in and work through the real pages with app.test_client(),
so the routes, models and repository are tested together.
"""
import pytest

from db import get_db
from models.invitation import Invitation
from models.notification import Notification


def register_and_login(client, name, email):
    password = "secret123"
    client.post("/register", data={"name": name, "email": email, "password": password, "confirm": password})
    client.post("/logout")
    assert client.post("/login", data={"email": email, "password": password}).status_code == 302
    return client


@pytest.fixture
def team(app):
    """Owen owns a board with one task; Gina accepted an invitation as a Team Member."""
    owen = register_and_login(app.test_client(), "Owen Owner", "owen@example.com")
    gina = register_and_login(app.test_client(), "Gina Guest", "gina@example.com")
    reply = owen.post("/boards/new", data={"name": "Launch", "description": "", "template_id": 1})
    board = int(reply.headers["Location"].rstrip("/").split("/")[-1])
    owen.post(f"/boards/{board}/invitations", data={"email": "gina@example.com", "role": "member"})
    with app.app_context():
        stage = get_db().execute("SELECT stage_id FROM stages WHERE board_id = ? ORDER BY position",
                                 (board,)).fetchone()[0]
        invitation = Invitation.pendingFor(2)[0].invitation_id
    gina.post(f"/boards/invitations/{invitation}/accept")
    owen.post("/tasks", json={"stage_id": stage, "title": "Write the report"})
    with app.app_context():
        task = get_db().execute("SELECT task_id FROM tasks").fetchone()[0]
    return {"owen": owen, "gina": gina, "board": board, "task": task, "app": app}


def notes(app, user_id):
    with app.app_context():
        return [(n.kind, n.message, n.is_read) for n in Notification.forUser(user_id)]


def test_an_invitation_notifies_the_invitee(team):
    assert notes(team["app"], 2) == [("invited", 'invited you to "Launch"', 0)]
    assert notes(team["app"], 1) == []


def test_assigning_a_task_notifies_the_assignee_but_not_yourself(team):
    owen, task = team["owen"], team["task"]
    owen.post(f"/tasks/{task}/assign", json={"assignee_id": 2})
    assert ("assigned", 'assigned you "Write the report"', 0) in notes(team["app"], 2)
    owen.post(f"/tasks/{task}/assign", json={"assignee_id": 1})       # self-assignment
    owen.post(f"/tasks/{task}/assign", json={"assignee_id": ""})      # unassign
    assert notes(team["app"], 1) == []


def test_a_mention_notifies_the_mentioned_member(team):
    team["owen"].post(f"/tasks/{team['task']}/comments", json={"content": "@Gina Guest please review"})
    assert ("mentioned", 'mentioned you on "Write the report"', 0) in notes(team["app"], 2)
    team["owen"].post(f"/tasks/{team['task']}/comments", json={"content": "no mention here"})
    assert len(notes(team["app"], 2)) == 2                             # invite + one mention


def test_badge_page_open_and_mark_all_read(team):
    gina, owen = team["gina"], team["owen"]
    owen.post(f"/tasks/{team['task']}/assign", json={"assignee_id": 2})
    page = gina.get("/notifications/")
    assert page.status_code == 200 and b"Owen Owner" in page.data and b"Mark all as read" in page.data
    assert b'Notifications <span class="pill pill-role">2</span>' in gina.get("/boards/").data

    with team["app"].app_context():
        assigned = [n for n in Notification.forUser(2) if n.kind == "assigned"][0]
    reply = gina.post(f"/notifications/{assigned.notification_id}/open")
    assert reply.status_code == 302 and reply.headers["Location"].endswith(f"/tasks/{team['task']}")
    with team["app"].app_context():
        assert Notification.unreadCount(2) == 1

    gina.post("/notifications/read-all")
    with team["app"].app_context():
        assert Notification.unreadCount(2) == 0
    assert b"Mark all as read" not in gina.get("/notifications/").data


def test_nobody_can_open_someone_elses_notification(team):
    with team["app"].app_context():
        invite = Notification.forUser(2)[0]
    assert team["owen"].post(f"/notifications/{invite.notification_id}/open").status_code == 404
    assert team["owen"].post("/notifications/999/open").status_code == 404
    with team["app"].app_context():
        assert Notification.unreadCount(2) == 1                       # still unread


def test_invitation_notification_opens_the_invitations_page(team):
    with team["app"].app_context():
        invite = Notification.forUser(2)[0]
    reply = team["gina"].post(f"/notifications/{invite.notification_id}/open")
    assert reply.headers["Location"].endswith("/boards/invitations")


def test_guests_are_sent_to_login(app):
    client = app.test_client()
    assert client.get("/notifications/").status_code == 302
    assert client.get("/notifications/").headers["Location"].startswith("/login")


def test_an_empty_inbox_explains_what_will_appear(app):
    client = register_and_login(app.test_client(), "New Person", "new@example.com")
    assert b"No notifications yet" in client.get("/notifications/").data
