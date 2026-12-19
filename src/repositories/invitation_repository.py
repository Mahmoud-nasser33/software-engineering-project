"""InvitationRepository: all SQL for the invitations table (Bonus 1C, FR-06).

Owner: Member B

The Invitation model (models/invitation.py) keeps the rules: who can be
invited, the 7-day expiry, only an open invitation can be answered. `now` is
passed in by the model (UTC text), so every time rule stays in the model.
"""
from repositories.base import BaseRepository


class InvitationRepository(BaseRepository):
    TABLE = "invitations"
    ID = "invitation_id"
    MODEL = "models.invitation.Invitation"

    @classmethod
    def pending_for_user(cls, user_id, now):
        """Returns: the user's open, unexpired invitations, newest first, with board_name and inviter_name."""
        return cls._all(
            "SELECT i.*, b.name AS board_name, u.name AS inviter_name "
            "FROM invitations i "
            "JOIN boards b ON b.board_id = i.board_id "
            "JOIN users u ON u.user_id = i.inviter_id "
            "WHERE i.invitee_id = ? AND i.status = 'pending' AND i.expires_at > ? "
            "ORDER BY i.sent_at DESC, i.invitation_id DESC",
            (user_id, now),
        )

    @classmethod
    def pending_for_board(cls, board_id, now):
        """Returns: the board's open, unexpired invitations, newest first, with invitee_name and invitee_email."""
        return cls._all(
            "SELECT i.*, u.name AS invitee_name, u.email AS invitee_email "
            "FROM invitations i JOIN users u ON u.user_id = i.invitee_id "
            "WHERE i.board_id = ? AND i.status = 'pending' AND i.expires_at > ? "
            "ORDER BY i.sent_at DESC, i.invitation_id DESC",
            (board_id, now),
        )

    @classmethod
    def expire_old(cls, board_id, invitee_id, now):
        """Mark the person's unanswered, expired invitations to this board as 'expired'."""
        cls._execute(
            "UPDATE invitations SET status = 'expired' "
            "WHERE board_id = ? AND invitee_id = ? AND status = 'pending' AND expires_at <= ?",
            (board_id, invitee_id, now),
        )

    @classmethod
    def has_pending(cls, board_id, invitee_id):
        """Returns: True if the person already has a pending invitation to this board."""
        return cls.count(board_id=board_id, invitee_id=invitee_id, status="pending") > 0
