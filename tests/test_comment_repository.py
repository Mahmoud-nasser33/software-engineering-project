"""Tests for CommentRepository (Bonus 1C). Owner: Member D."""
from models.comment import Comment
from repositories.comment_repository import CommentRepository
from support import add_member, make_board, make_stage, make_task, make_user


def _setup(db):
    owner = make_user("Sara Ahmed")
    member = make_user("Ali Hassan")
    board = make_board(owner)
    add_member(board, member, "member")
    task = make_task(make_stage(board, "To Do", 1), owner, title="Write report")
    return owner, member, board, task


def test_members_board_and_comments_with_author_names(db):
    owner, member, board, task = _setup(db)
    assert [m["name"] for m in CommentRepository.members_of_board(board)] == ["Ali Hassan", "Sara Ahmed"]
    assert CommentRepository.board_of_task(task) == board

    CommentRepository.insert(task_id=task, author_id=owner, content="one")
    CommentRepository.insert(task_id=task, author_id=member, content="two")
    comments = CommentRepository.for_task(task)
    assert [(c["content"], c["author_name"]) for c in comments] == [("one", "Sara Ahmed"), ("two", "Ali Hassan")]


def test_replace_mentions_keeps_only_the_new_ones(db):
    owner, member, _board, task = _setup(db)
    comment = CommentRepository.insert(task_id=task, author_id=owner, content="hi")
    CommentRepository.replace_mentions(comment, [member])
    assert CommentRepository.mention_names([comment]) == {comment: ["Ali Hassan"]}
    CommentRepository.replace_mentions(comment, [owner])
    assert CommentRepository.mention_names([comment]) == {comment: ["Sara Ahmed"]}
    CommentRepository.replace_mentions(comment, [])
    assert CommentRepository.mention_names([comment]) == {}
    assert CommentRepository.mention_names([]) == {}


def test_recent_mentions_newest_first_members_only_and_not_own(db):
    owner, member, _board, task = _setup(db)
    outsider = make_user("Nora Outsider")
    first = CommentRepository.insert(task_id=task, author_id=owner, content="one")
    second = CommentRepository.insert(task_id=task, author_id=owner, content="two")
    own = CommentRepository.insert(task_id=task, author_id=member, content="mine")
    CommentRepository.replace_mentions(first, [member, outsider])
    CommentRepository.replace_mentions(second, [member])
    CommentRepository.replace_mentions(own, [member])

    recent = CommentRepository.recent_mentions_for(member, 5)
    assert [r["content"] for r in recent] == ["two", "one"]          # newest first, own comment skipped
    assert CommentRepository.recent_mentions_for(member, 1)[0]["content"] == "two"
    assert CommentRepository.recent_mentions_for(outsider, 5) == []   # not a member of the board


def test_edit_content_stamps_edited_at(db):
    owner, _member, _board, task = _setup(db)
    comment = CommentRepository.insert(task_id=task, author_id=owner, content="old")
    assert CommentRepository.get(comment).edited_at is None
    CommentRepository.edit_content(comment, "new")
    stored = CommentRepository.get(comment)
    assert isinstance(stored, Comment) and stored.content == "new" and stored.edited_at is not None
