"""Invitation model (invitations table). FR-06.

Owner: Member B
"""
from models.base import Model


class Invitation(Model):
    TABLE = "invitations"
    ID = "invitation_id"

    def accept(self):
        """Returns: None: status becomes 'accepted'."""
        raise NotImplementedError("Invitation.accept")

    def decline(self):
        """Returns: None."""
        raise NotImplementedError("Invitation.decline")

    def isExpired(self):
        """Returns: bool."""
        raise NotImplementedError("Invitation.isExpired")
