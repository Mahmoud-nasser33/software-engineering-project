"""Unit tests for Member D's Phase 5 features: FR-15 checklists, FR-16 comments, FR-17 labels,
plus Task.unassignMember (used by FR-07) and Task.touch (FR-14)."""
from types import SimpleNamespace

import pytest
from flask import url_for

from models.checklist_item import ChecklistItem
from models.comment import Comment
from models.label import Label
from models.task import Task


@pytest.fixture
def world(db):
    """A board with an Owner, a Team Member (Sara), a Viewer and an outsider, and one task."""
    def insert(sql, *args):
        return db.execute(sql, args).lastrowid

    users = {}
    for key, name in [("owner", "Olivia Owner"), ("member", "Sara Member"),
                      ("viewer", "Victor Viewer"), ("outsider", "Nora Outsider")]:
        users[key] = insert("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                            name, f"{key}@example.com", "hash")
    board = insert("INSERT INTO boards (name) VALUES (?)", "Board A")
    other_board = insert("INSERT INTO boards (name) VALUES (?)", "Board B")
    for key, role in [("owner", "owner"), ("member", "member"), ("viewer", "viewer")]:
        insert("INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, ?)",
               board, users[key], role)
    insert("INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, 'owner')",
           other_board, users["outsider"])
    todo = insert("INSERT INTO stages (board_id, name, position) VALUES (?, 'To Do', 1)", board)
    insert("INSERT INTO stages (board_id, name, position) VALUES (?, 'Done', 2)", board)
    other_stage = insert("INSERT INTO stages (board_id, name, position) VALUES (?, 'To Do', 1)", other_board)
    task = insert("INSERT INTO tasks (stage_id, created_by, title, position) VALUES (?, ?, 'Task 1', 1)",
                  todo, users["owner"])
    other_task = insert("INSERT INTO tasks (stage_id, created_by, title, position) VALUES (?, ?, 'Task B', 1)",
                        other_stage, users["outsider"])
    db.commit()
    return SimpleNamespace(db=db, users=SimpleNamespace(**users), board=board, other_board=other_board,
                           task=task, other_task=other_task, stage=todo)


def _activity(db, task_id):
    return db.execute("SELECT last_activity_at FROM tasks WHERE task_id = ?", (task_id,)).fetchone()[0]


# ---------------------------------------------------------------- FR-15 checklists
def test_empty_checklist_item_is_ignored(world):
    assert ChecklistItem.add(world.task, "   ") is None
    assert ChecklistItem.progress(world.task) == (0, 0)


def test_checklist_progress_counts_done_over_total(world):
    first = ChecklistItem.add(world.task, "write tests")
    ChecklistItem.add(world.task, "review")
    ChecklistItem.add(world.task, "merge")
    first.toggle()
    assert ChecklistItem.progress(world.task) == (1, 3)
    assert ChecklistItem.progressForTasks([world.task, world.other_task]) == {world.task: (1, 3)}


def test_ticking_every_item_does_not_move_the_task(world):
    items = [ChecklistItem.add(world.task, text) for text in ("a", "b")]
    for item in items:
        item.toggle()
    assert ChecklistItem.progress(world.task) == (2, 2)
    assert Task.get(world.task).stage_id == world.stage


def test_deleted_checklist_item_leaves_the_count(world):
    keep = ChecklistItem.add(world.task, "keep")
    gone = ChecklistItem.add(world.task, "gone")
    keep.toggle()
    gone.delete()
    assert ChecklistItem.progress(world.task) == (1, 1)


def test_editing_a_checklist_item_to_empty_keeps_the_old_text(world):
    item = ChecklistItem.add(world.task, "original")
    assert item.edit("  ") is False
    assert ChecklistItem.get(item.item_id).text == "original"


# ---------------------------------------------------------------- FR-16 comments
def test_mention_of_a_member_is_saved(world):
    Comment.add(world.task, world.users.owner, "Please check this @Sara Member, thanks")
    rows = world.db.execute("SELECT user_id FROM comment_mentions").fetchall()
    assert [r[0] for r in rows] == [world.users.member]


def test_mention_of_a_non_member_stays_plain_text(world):
    comment = Comment.add(world.task, world.users.owner, "Ask @Nora Outsider about it")
    assert world.db.execute("SELECT COUNT(*) FROM comment_mentions").fetchone()[0] == 0
    shown = Comment.forTask(world.task)[0]
    assert shown["mentions"] == [] and "mention" not in str(shown["html"])
    assert Comment.get(comment.comment_id).content == "Ask @Nora Outsider about it"


def test_empty_comment_is_not_saved(world):
    with pytest.raises(ValueError):
        Comment.add(world.task, world.users.owner, "   ")
    assert world.db.execute("SELECT COUNT(*) FROM comments").fetchone()[0] == 0


def test_editing_someone_elses_comment_is_refused(world):
    comment = Comment.add(world.task, world.users.owner, "original text")
    with pytest.raises(PermissionError):
        comment.edit("hacked", world.users.member)
    with pytest.raises(PermissionError):
        comment.delete(world.users.member)
    assert Comment.get(comment.comment_id).content == "original text"


def test_author_can_edit_and_delete_own_comment(world):
    comment = Comment.add(world.task, world.users.member, "first")
    comment.edit("second @Olivia Owner", world.users.member)
    stored = Comment.get(comment.comment_id)
    assert stored.content == "second @Olivia Owner" and stored.edited_at is not None
    assert world.db.execute("SELECT user_id FROM comment_mentions").fetchone()[0] == world.users.owner
    comment.delete(world.users.member)
    assert Comment.get(comment.comment_id) is None


def test_comment_resets_the_card_age(world):
    world.db.execute("UPDATE tasks SET last_activity_at = '2000-01-01 00:00:00' WHERE task_id = ?", (world.task,))
    Comment.add(world.task, world.users.owner, "ping")
    assert _activity(world.db, world.task) != "2000-01-01 00:00:00"


def test_recent_mentions_newest_first_and_only_own_boards(world):
    Comment.add(world.task, world.users.owner, "one @Sara Member")
    Comment.add(world.task, world.users.owner, "two @Sara Member")
    recent = Comment.recentMentionsFor(world.users.member, limit=5)
    assert [r["content"] for r in recent] == ["two @Sara Member", "one @Sara Member"]
    assert recent[0]["board_id"] == world.board and recent[0]["task_title"] == "Task 1"
    assert Comment.recentMentionsFor(world.users.member, limit=1)[0]["content"] == "two @Sara Member"
    assert Comment.recentMentionsFor(world.users.outsider) == []


# ---------------------------------------------------------------- FR-17 labels
def test_duplicate_label_name_reuses_the_existing_label(world):
    first = Label.create(world.board, "Bug", "#E53935")
    second = Label.create(world.board, "  bug ", "#00AA00")
    assert second.label_id == first.label_id and second.colour == "#E53935"
    assert len(Label.forBoard(world.board)) == 1


def test_label_needs_a_valid_colour_and_name(world):
    with pytest.raises(ValueError):
        Label.create(world.board, "Bug", "red")
    with pytest.raises(ValueError):
        Label.create(world.board, " ", "#FF0000")


def test_a_task_can_carry_several_labels(world):
    bug = Label.create(world.board, "Bug", "#E53935")
    ui = Label.create(world.board, "UI", "#1E88E5")
    assert bug.attach(world.task) is True
    assert bug.attach(world.task) is False
    ui.attach(world.task)
    names = [lb["name"] for lb in Label.forTasks([world.task])[world.task]]
    assert names == ["Bug", "UI"]
    bug.detach(world.task)
    assert [lb["name"] for lb in Label.forTasks([world.task])[world.task]] == ["UI"]


def test_label_of_another_board_cannot_be_attached(world):
    foreign = Label.create(world.other_board, "Foreign", "#123456")
    with pytest.raises(ValueError):
        foreign.attach(world.task)


def test_deleting_a_label_removes_it_from_tasks(world):
    label = Label.create(world.board, "Temp", "#123456")
    label.attach(world.task)
    label.delete()
    assert Label.forTasks([world.task]) == {}


def test_renaming_to_an_existing_name_is_refused(world):
    Label.create(world.board, "Bug", "#E53935")
    other = Label.create(world.board, "UI", "#1E88E5")
    with pytest.raises(ValueError):
        other.rename("bug")


# ---------------------------------------------------------------- shared methods
def test_unassign_member_only_touches_that_board_and_user(world):
    world.db.execute("UPDATE tasks SET assignee_id = ? WHERE task_id = ?", (world.users.member, world.task))
    world.db.execute("UPDATE tasks SET assignee_id = ? WHERE task_id = ?", (world.users.member, world.other_task))
    assert Task.unassignMember(world.board, world.users.member) == 1
    assert Task.get(world.task).assignee_id is None
    assert Task.get(world.other_task).assignee_id == world.users.member


# ---------------------------------------------------------------- routes (server-side permission checks)
def _login(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def test_viewer_cannot_comment_or_edit_checklist(app, client, world):
    _login(client, world.users.viewer)
    with app.test_request_context():
        comment_url = url_for("tasks.add_comment", task_id=world.task)
        checklist_url = url_for("tasks.add_checklist_item", task_id=world.task)
    assert client.post(comment_url, json={"content": "hello"}).status_code == 403
    assert client.post(checklist_url, json={"text": "item"}).status_code == 403
    assert world.db.execute("SELECT COUNT(*) FROM comments").fetchone()[0] == 0


def test_route_refuses_editing_someone_elses_comment(app, client, world):
    comment = Comment.add(world.task, world.users.owner, "owner wrote this")
    world.db.commit()
    _login(client, world.users.member)
    with app.test_request_context():
        url = url_for("tasks.edit_comment", task_id=world.task, comment_id=comment.comment_id)
    response = client.post(url, json={"content": "changed"})
    assert response.status_code == 403
    assert world.db.execute("SELECT content FROM comments").fetchone()[0] == "owner wrote this"
