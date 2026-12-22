"""Checks that the skeleton itself works before any feature is added."""
import sqlite3

import pytest

EXPECTED_TABLES = {
    "users", "password_reset_tokens", "board_templates", "boards", "board_memberships",
    "invitations", "stages", "tasks", "checklist_items", "labels", "task_labels",
    "comments", "comment_mentions", "activity_log",
    "task_dependencies",  # FR-25 (bonus), from db/migrations
    "saved_views",  # FR-24 (bonus)
    "notifications",  # FR-22 (bonus), from db/migrations
}


def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Team" in response.data


def test_landing_page_has_the_demo_video(client):
    page = client.get("/").data
    assert b'href="#demo-film"' in page and b'id="demo-film"' in page
    for name, kind in (("team-kanban-demo.mp4", "video/mp4"), ("team-kanban-demo.jpg", "image/jpeg")):
        url = "/static/video/" + name
        assert url.encode() in page
        # Browsers ask for the video in parts, which is what makes seeking work.
        part = client.get(url, headers={"Range": "bytes=0-99"})
        assert part.status_code == 206
        assert part.mimetype == kind
        assert len(part.data) == 100


def test_unknown_page_shows_404(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert b"Page not found" in response.data


def test_all_tables_created(db):
    rows = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    names = {r["name"] for r in rows} - {"sqlite_sequence"}
    assert names == EXPECTED_TABLES


def test_four_board_templates_seeded(db):
    names = [r["name"] for r in db.execute("SELECT name FROM board_templates ORDER BY template_id")]
    assert names == ["Basic", "Scrum Sprint", "Bug Tracking", "Blank"]


def test_foreign_keys_are_enforced(db):
    # a stage pointing at a board that does not exist must be refused
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO stages (board_id, name, position) VALUES (999, 'To Do', 1)")


def test_transaction_rolls_back_on_error(app):
    from db import get_db, transaction
    with app.app_context():
        with pytest.raises(sqlite3.IntegrityError):
            with transaction():
                get_db().execute("INSERT INTO boards (name) VALUES ('Kept?')")
                get_db().execute("INSERT INTO boards (name) VALUES ('')")  # breaks the CHECK
        count = get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0]
        assert count == 0
