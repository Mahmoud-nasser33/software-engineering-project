"""PasswordResetToken model (password_reset_tokens table). FR-02.

Owner: Member A
"""
from models.base import Model


class PasswordResetToken(Model):
    TABLE = "password_reset_tokens"
    ID = "token"

    @classmethod
    def create(cls, user):
        """Returns: new token valid for RESET_TOKEN_MINUTES."""
        raise NotImplementedError("PasswordResetToken.create")

    def isValid(self):
        """Returns: bool: not used and not expired."""
        raise NotImplementedError("PasswordResetToken.isValid")

    def markUsed(self):
        """Returns: None."""
        raise NotImplementedError("PasswordResetToken.markUsed")
