"""Bonus item 3: integration tests for the task routes with app.test_client().

Covers the checklist, comment and label routes of the task panel (FR-15, FR-16, FR-17)
and the label routes of Board Settings. Owner: Member D.
"""
import pytest
from flask import url_for

from db import get_db
from support import add_member, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Sara Ahmed")
    member = make_user("Ali Hassan")
    viewer = make_user("Aya Salem")
    board_id = make_board(owner)
    add_member(board_id, member, "member")
    add_member(board_id, viewer, "viewer")
    todo = make_stage(board_id, "To Do", 1)
    task = make_task(todo, owner, title="Write report")
    return {"id": board_id, "owner": owner, "member": member, "viewer": viewer, "task": task}


def count(sql, *args):
    return get_db().execute(sql, args).fetchone()[0]


def post(client, url, **data):
    return client.post(url, json=data)


# ---------------------------------------------------------------- checklist (FR-15)
def test_checklist_add_toggle_edit_delete(client, board):
    login(client, board["member"])
    base = f"/tasks/{board['task']}/checklist"

    assert post(client, base, text="  write tests  ").status_code == 200
    item = get_db().execute("SELECT * FROM checklist_items").fetchone()
    assert item["text"] == "write tests" and item["is_done"] == 0

    assert post(client, f"{base}/{item['item_id']}/toggle").status_code == 200
    assert count("SELECT is_done FROM checklist_items") == 1

    assert post(client, f"{base}/{item['item_id']}/edit", text="review").status_code == 200
    assert count("SELECT COUNT(*) FROM checklist_items WHERE text = 'review'") == 1

    assert post(client, f"{base}/{item['item_id']}/delete").status_code == 200
    assert count("SELECT COUNT(*) FROM checklist_items") == 0


def test_empty_checklist_item_is_ignored_by_the_route(client, board):
    login(client, board["owner"])
    post(client, f"/tasks/{board['task']}/checklist", text="   ")
    assert count("SELECT COUNT(*) FROM checklist_items") == 0


def test_ticking_all_items_keeps_the_task_in_its_stage(client, board):
    login(client, board["owner"])
    stage_before = count("SELECT stage_id FROM tasks WHERE task_id = ?", board["task"])
    base = f"/tasks/{board['task']}/checklist"
    post(client, base, text="one")
    item_id = count("SELECT item_id FROM checklist_items")
    post(client, f"{base}/{item_id}/toggle")
    assert count("SELECT SUM(is_done) FROM checklist_items") == 1
    assert count("SELECT stage_id FROM tasks WHERE task_id = ?", board["task"]) == stage_before


def test_viewer_cannot_change_the_checklist(client, board):
    login(client, board["viewer"])
    response = post(client, f"/tasks/{board['task']}/checklist", text="nope")
    assert response.status_code == 403
    assert count("SELECT COUNT(*) FROM checklist_items") == 0


def test_checklist_item_of_another_task_is_not_found(client, board):
    login(client, board["owner"])
    other = make_task(count("SELECT stage_id FROM tasks"), board["owner"], title="Other", position=2)
    post(client, f"/tasks/{board['task']}/checklist", text="mine")
    item_id = count("SELECT item_id FROM checklist_items")
    response = post(client, f"/tasks/{other}/checklist/{item_id}/delete")
    assert response.status_code == 404
    assert count("SELECT COUNT(*) FROM checklist_items") == 1


# ---------------------------------------------------------------- comments (FR-16)
def test_member_adds_a_comment_with_a_mention(client, board):
    login(client, board["owner"])
    response = post(client, f"/tasks/{board['task']}/comments", content="Please check @Ali Hassan")
    assert response.status_code == 200
    assert count("SELECT COUNT(*) FROM comments") == 1
    assert count("SELECT user_id FROM comment_mentions") == board["member"]


def test_mention_of_a_non_member_stays_plain_text(client, board):
    make_user("Nora Outsider")
    login(client, board["owner"])
    post(client, f"/tasks/{board['task']}/comments", content="Ask @Nora Outsider")
    assert count("SELECT COUNT(*) FROM comments") == 1
    assert count("SELECT COUNT(*) FROM comment_mentions") == 0


def test_empty_comment_is_refused_and_viewer_cannot_comment(client, board):
    login(client, board["member"])
    assert post(client, f"/tasks/{board['task']}/comments", content="  ").status_code == 400
    login(client, board["viewer"])
    assert post(client, f"/tasks/{board['task']}/comments", content="hi").status_code == 403
    assert count("SELECT COUNT(*) FROM comments") == 0


def test_only_the_author_can_edit_or_delete_a_comment(client, board):
    login(client, board["owner"])
    post(client, f"/tasks/{board['task']}/comments", content="original")
    comment_id = count("SELECT comment_id FROM comments")
    base = f"/tasks/{board['task']}/comments/{comment_id}"

    login(client, board["member"])
    assert post(client, f"{base}/edit", content="hacked").status_code == 403
    assert post(client, f"{base}/delete").status_code == 403
    assert get_db().execute("SELECT content FROM comments").fetchone()[0] == "original"

    login(client, board["owner"])
    assert post(client, f"{base}/edit", content="changed").status_code == 200
    row = get_db().execute("SELECT content, edited_at FROM comments").fetchone()
    assert row["content"] == "changed" and row["edited_at"] is not None
    assert post(client, f"{base}/delete").status_code == 200
    assert count("SELECT COUNT(*) FROM comments") == 0


def test_mentionable_list_and_task_page_show_comments(client, board):
    login(client, board["owner"])
    post(client, f"/tasks/{board['task']}/comments", content="hello team")
    listing = client.get(f"/tasks/{board['task']}/mentionable")
    assert listing.status_code == 200
    names = [m["name"] for m in listing.json["members"]]
    assert "Ali Hassan" in names and "Aya Salem" in names
    page = client.get(f"/tasks/{board['task']}").get_data(as_text=True)
    assert "hello team" in page and "Checklist" in page and "Labels" in page


# ---------------------------------------------------------------- task labels (FR-17)
def test_create_attach_and_remove_a_label_on_a_task(client, board):
    login(client, board["member"])
    base = f"/tasks/{board['task']}/labels"
    assert post(client, base, name="Bug", colour="#e53935").status_code == 200
    label_id = count("SELECT label_id FROM labels")
    assert count("SELECT colour FROM labels") == "#E53935"
    assert count("SELECT COUNT(*) FROM task_labels") == 1

    assert post(client, f"{base}/{label_id}/remove").status_code == 200
    assert count("SELECT COUNT(*) FROM task_labels") == 0
    assert count("SELECT COUNT(*) FROM labels") == 1      # the label stays on the board


def test_duplicate_label_name_is_reused(client, board):
    login(client, board["owner"])
    other = make_task(count("SELECT stage_id FROM tasks"), board["owner"], title="Two", position=2)
    post(client, f"/tasks/{board['task']}/labels", name="Bug", colour="#E53935")
    post(client, f"/tasks/{other}/labels", name="bug", colour="#00AA00")
    assert count("SELECT COUNT(*) FROM labels") == 1
    assert count("SELECT COUNT(*) FROM task_labels") == 2


def test_label_needs_a_hex_colour_and_viewer_is_refused(client, board):
    login(client, board["owner"])
    assert post(client, f"/tasks/{board['task']}/labels", name="Bug", colour="red").status_code == 400
    login(client, board["viewer"])
    assert post(client, f"/tasks/{board['task']}/labels", name="Bug", colour="#E53935").status_code == 403
    assert count("SELECT COUNT(*) FROM labels") == 0


# ---------------------------------------------------------------- label settings (Board Settings)
def _urls(app, board_id, label_id=None):
    with app.test_request_context():
        urls = {"create": url_for("stages.create_board_label", board_id=board_id)}
        if label_id is not None:
            urls["update"] = url_for("stages.update_board_label", board_id=board_id, label_id=label_id)
            urls["delete"] = url_for("stages.delete_board_label", board_id=board_id, label_id=label_id)
        return urls


def test_owner_creates_renames_recolours_and_deletes_a_label(app, client, board):
    login(client, board["owner"])
    client.post(_urls(app, board["id"])["create"], data={"name": "Urgent", "colour": "#FF0000"})
    client.post(_urls(app, board["id"])["create"], data={"name": "urgent", "colour": "#00FF00"})
    assert count("SELECT COUNT(*) FROM labels") == 1          # duplicate reused

    label_id = count("SELECT label_id FROM labels")
    urls = _urls(app, board["id"], label_id)
    client.post(urls["update"], data={"name": "Critical", "colour": "#0000ff"})
    row = get_db().execute("SELECT name, colour FROM labels").fetchone()
    assert (row["name"], row["colour"]) == ("Critical", "#0000FF")

    post(client, f"/tasks/{board['task']}/labels", label_id=label_id)
    assert count("SELECT COUNT(*) FROM task_labels") == 1
    client.post(urls["delete"])
    assert count("SELECT COUNT(*) FROM labels") == 0
    assert count("SELECT COUNT(*) FROM task_labels") == 0      # removed from the task
    assert count("SELECT COUNT(*) FROM tasks WHERE task_id = ?", board["task"]) == 1


def test_member_cannot_manage_board_labels(app, client, board):
    login(client, board["member"])
    response = client.post(_urls(app, board["id"])["create"], data={"name": "Nope", "colour": "#FF0000"})
    assert response.status_code in (302, 403)
    assert count("SELECT COUNT(*) FROM labels") == 0
