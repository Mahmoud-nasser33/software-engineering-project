"""BoardMembership model (board_memberships table). FR-04, FR-07.

Owner: Member B
"""
from models.base import Model


class BoardMembership(Model):
    TABLE = "board_memberships"
    ID = "board_id"   # the key is (board_id, user_id): use find(), not get()

    @classmethod
    def get(cls, record_id):
        raise TypeError("BoardMembership has a two-column key: use find(board_id, user_id)")

    @classmethod
    def find(cls, board_id, user_id):
        """Returns: BoardMembership or None."""
        raise NotImplementedError("BoardMembership.find")

    def changeRole(self, role):
        """Returns: None."""
        raise NotImplementedError("BoardMembership.changeRole")

    def canEdit(self):
        """Returns: bool: role is 'owner' or 'member'."""
        raise NotImplementedError("BoardMembership.canEdit")

    def isOwner(self):
        """Returns: bool."""
        raise NotImplementedError("BoardMembership.isOwner")
