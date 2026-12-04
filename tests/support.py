"""Helpers for Member C's tests (stages, WIP limits, moving tasks).

make_* functions insert rows straight into the database, so these tests do not
depend on other members' features (register, create board, create task).

The teammate_stubs fixture fills in the few methods of other members that the
stage and move code calls (BoardMembership.find / canEdit / isOwner,
ActivityLog.record, Board.completionStage) with minimal versions that follow
the agreed behaviour. Delete the fixture once those methods are merged into main.
"""
import pytest

from db import get_db


def make_user(name="Mona Adel", email=None):
    email = email or f"{name.split()[0].lower()}@example.com"
    cur = get_db().execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, 'x')", (name, email)
    )
    get_db().commit()
    return cur.lastrowid


def make_board(owner_id, name="Graduation Project", archived=False):
    conn = get_db()
    board_id = conn.execute(
        "INSERT INTO boards (name, is_archived) VALUES (?, ?)", (name, int(archived))
    ).lastrowid
    conn.execute(
        "INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, 'owner')",
        (board_id, owner_id),
    )
    conn.commit()
    return board_id


def add_member(board_id, user_id, role="member"):
    get_db().execute(
        "INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, ?)",
        (board_id, user_id, role),
    )
    get_db().commit()


def make_stage(board_id, name, position, wip_limit=None):
    cur = get_db().execute(
        "INSERT INTO stages (board_id, name, position, wip_limit) VALUES (?, ?, ?, ?)",
        (board_id, name, position, wip_limit),
    )
    get_db().commit()
    return cur.lastrowid


def make_task(stage_id, created_by, title="Fix login bug", position=1, blocked_reason=None):
    cur = get_db().execute(
        "INSERT INTO tasks (stage_id, created_by, title, position, is_blocked, blocked_reason) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (stage_id, created_by, title, position, int(blocked_reason is not None), blocked_reason),
    )
    get_db().commit()
    return cur.lastrowid


def log_entries(board_id):
    rows = get_db().execute(
        "SELECT action_type, details, task_id FROM activity_log WHERE board_id = ? ORDER BY log_id",
        (board_id,),
    )
    return [dict(r) for r in rows]


def login(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


@pytest.fixture
def teammate_stubs(monkeypatch):
    from models.activity_log import ActivityLog
    from models.board import Board
    from models.board_membership import BoardMembership
    from models.stage import Stage

    def find(cls, board_id, user_id):
        row = get_db().execute(
            "SELECT * FROM board_memberships WHERE board_id = ? AND user_id = ?", (board_id, user_id)
        ).fetchone()
        return cls.from_row(row)

    def record(cls, board_id, user_id, action_type, details, task_id=None):
        get_db().execute(
            "INSERT INTO activity_log (board_id, user_id, task_id, action_type, details) VALUES (?, ?, ?, ?, ?)",
            (board_id, user_id, task_id, action_type, details),
        )

    monkeypatch.setattr(BoardMembership, "find", classmethod(find))
    monkeypatch.setattr(BoardMembership, "canEdit", lambda self: self.role in ("owner", "member"))
    monkeypatch.setattr(BoardMembership, "isOwner", lambda self: self.role == "owner")
    monkeypatch.setattr(ActivityLog, "record", classmethod(record))
    monkeypatch.setattr(Board, "completionStage", lambda self: Stage.forBoard(self.board_id)[-1])
