"""BoardMembership model (board_memberships table). FR-04, FR-07.

Owner: Member B

One row links one user to one board with a role: owner, member or viewer.
Every protected route asks this class "what is this user's role on this board?".

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.

All SQL lives in MembershipRepository (Bonus 1C); this class keeps the rules.
"""
from models.base import Model
from repositories.membership_repository import MembershipRepository

ROLES = ("owner", "member", "viewer")
CHANGEABLE_ROLES = ("member", "viewer")   # the Owner role only moves through transferOwnership()


def _unassign_tasks(board_id, user_id):
    """Clear the assignee of this user's tasks on the board (same transaction as the caller).

    Uses Member D's Task.unassignMember(board_id, user_id). Returns: how many tasks were
    unassigned (tests/test_members.py checks that number).
    """
    from models.task import Task  # imported here to avoid a circular import
    return Task.unassignMember(board_id, user_id)


class BoardMembership(Model):
    TABLE = "board_memberships"
    ID = "board_id"   # the key is (board_id, user_id): use find(), not get()
    REPOSITORY = MembershipRepository

    @classmethod
    def get(cls, record_id):
        raise TypeError("BoardMembership has a two-column key: use find(board_id, user_id)")

    @classmethod
    def find(cls, board_id, user_id):
        """Returns: BoardMembership or None (the user is not on this board)."""
        return MembershipRepository.find_member(board_id, user_id)

    @classmethod
    def members(cls, board_id):
        """Returns: list of everyone on the board: the Owner first, then by name.

        Every item also has name, email and avatar. Used by the Members page,
        D's @mention and assignee lists and C's assignee filter.

        NOTE FOR D AND C: every item has user_id, name, email, avatar and role
        ('owner', 'member' or 'viewer'). For assignee lists keep only owner and member.
        """
        return MembershipRepository.members(board_id)

    @classmethod
    def add(cls, board_id, user_id, role):
        """Returns: the new BoardMembership. Does not commit (the caller uses a transaction).

        The database allows only one 'owner' per board (unique index in schema.sql).
        """
        if role not in ROLES:
            raise ValueError("Role must be owner, member or viewer.")
        MembershipRepository.insert(board_id=board_id, user_id=user_id, role=role)
        return cls.find(board_id, user_id)

    # ---------- FR-07: manage members ----------

    def changeRole(self, role):
        """Returns: int, how many tasks lost their assignee (0 unless the member became a Viewer).

        Only Team Member and Viewer can be set here; the Owner's role never
        changes this way. A Viewer cannot hold tasks, so a demoted member's
        tasks become unassigned in the same transaction.
        """
        if self.role == "owner":
            raise ValueError("The Board Owner's role cannot be changed. Transfer ownership first.")
        if role not in CHANGEABLE_ROLES:
            raise ValueError("Choose Team Member or Viewer.")
        if role == self.role:
            return 0
        MembershipRepository.set_role(self.board_id, self.user_id, role)
        self.role = role
        return _unassign_tasks(self.board_id, self.user_id) if role == "viewer" else 0

    def remove(self):
        """Returns: int, how many tasks became unassigned; the member is off the board.

        The Owner cannot be removed. The unassigning and the delete are one unit:
        call this inside db.transaction().
        """
        if self.role == "owner":
            raise ValueError("The Board Owner cannot be removed. Transfer ownership first.")
        unassigned = _unassign_tasks(self.board_id, self.user_id)
        MembershipRepository.remove(self.board_id, self.user_id)
        return unassigned

    def leave(self):
        """Returns: int, how many tasks became unassigned; the user is off the board.

        The Owner must transfer ownership before leaving.
        """
        if self.role == "owner":
            raise ValueError("You are the Board Owner. Transfer ownership to another member before you leave.")
        return self.remove()

    def transferOwnership(self, new_owner_id):
        """Returns: the new owner's BoardMembership. Call it on the current Owner's membership.

        The new owner must already be on the board; the old Owner becomes a Team
        Member. The old Owner is demoted first because the database allows only
        one 'owner' row per board.
        """
        if self.role != "owner":
            raise ValueError("Only the Board Owner can transfer ownership.")
        if new_owner_id == self.user_id:
            raise ValueError("You are already the Board Owner.")
        target = BoardMembership.find(self.board_id, new_owner_id)
        if target is None:
            raise ValueError("The new owner must be a member of this board.")
        MembershipRepository.set_role(self.board_id, self.user_id, "member")
        MembershipRepository.set_role(self.board_id, new_owner_id, "owner")
        self.role = "member"
        return BoardMembership.find(self.board_id, new_owner_id)

    def canEdit(self):
        """Returns: bool: role is 'owner' or 'member' (a viewer can only look)."""
        return self.role in ("owner", "member")

    def isOwner(self):
        """Returns: bool: this user is the Board Owner."""
        return self.role == "owner"
