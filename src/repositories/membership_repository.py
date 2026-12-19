"""MembershipRepository: all SQL for the board_memberships table (Bonus 1C).

Owner: Member B

The BoardMembership model (models/board_membership.py) keeps the rules: the
Owner cannot be removed or demoted, ownership moves only by a transfer, a
Viewer holds no tasks. The table has a two-column key (board_id, user_id), so
the generic get / update / delete do not fit it: use the methods below.
"""
from repositories.base import BaseRepository


class MembershipRepository(BaseRepository):
    TABLE = "board_memberships"
    ID = "board_id"   # first half of the key only; never call get() / update() / delete()
    MODEL = "models.board_membership.BoardMembership"

    @classmethod
    def find_member(cls, board_id, user_id):
        """Returns: the membership, or None when the user is not on the board."""
        return cls.find_one(board_id=board_id, user_id=user_id)

    @classmethod
    def members(cls, board_id):
        """Returns: everyone on the board with name, email and avatar: the Owner first, then by name."""
        return cls._all(
            "SELECT bm.*, u.name, u.email, u.avatar FROM board_memberships bm "
            "JOIN users u ON u.user_id = bm.user_id WHERE bm.board_id = ? "
            "ORDER BY bm.role = 'owner' DESC, u.name COLLATE NOCASE",
            (board_id,),
        )

    @classmethod
    def set_role(cls, board_id, user_id, role):
        cls._execute(
            "UPDATE board_memberships SET role = ? WHERE board_id = ? AND user_id = ?",
            (role, board_id, user_id),
        )

    @classmethod
    def remove(cls, board_id, user_id):
        cls._execute("DELETE FROM board_memberships WHERE board_id = ? AND user_id = ?", (board_id, user_id))
