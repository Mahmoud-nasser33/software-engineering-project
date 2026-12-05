"""BoardMembership model (board_memberships table). FR-04, FR-07.

Owner: Member B

One row links one user to one board with a role: owner, member or viewer.
Every protected route asks this class "what is this user's role on this board?".
"""
from db import get_db
from models.base import Model

ROLES = ("owner", "member", "viewer")


class BoardMembership(Model):
    TABLE = "board_memberships"
    ID = "board_id"   # the key is (board_id, user_id): use find(), not get()

    @classmethod
    def get(cls, record_id):
        raise TypeError("BoardMembership has a two-column key: use find(board_id, user_id)")

    @classmethod
    def find(cls, board_id, user_id):
        """Returns: BoardMembership or None (the user is not on this board)."""
        row = get_db().execute(
            "SELECT * FROM board_memberships WHERE board_id = ? AND user_id = ?",
            (board_id, user_id),
        ).fetchone()
        return cls.from_row(row)

    @classmethod
    def add(cls, board_id, user_id, role):
        """Returns: the new BoardMembership. Does not commit (the caller uses a transaction).

        The database allows only one 'owner' per board (unique index in schema.sql).
        """
        if role not in ROLES:
            raise ValueError("Role must be owner, member or viewer.")
        get_db().execute(
            "INSERT INTO board_memberships (board_id, user_id, role) VALUES (?, ?, ?)",
            (board_id, user_id, role),
        )
        return cls.find(board_id, user_id)

    def changeRole(self, role):
        """Returns: None (Phase 5, FR-07)."""
        raise NotImplementedError("BoardMembership.changeRole")

    def canEdit(self):
        """Returns: bool: role is 'owner' or 'member' (a viewer can only look)."""
        return self.role in ("owner", "member")

    def isOwner(self):
        """Returns: bool: this user is the Board Owner."""
        return self.role == "owner"
