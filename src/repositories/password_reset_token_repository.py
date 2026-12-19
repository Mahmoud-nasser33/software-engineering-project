"""PasswordResetTokenRepository: SQL for the password_reset_tokens table (Bonus 1C, FR-02).

Owner: Member A

The generic get / insert / update of BaseRepository are all FR-02 needs. The
expiry and one-time-use rules stay in models/password_reset_token.py.
"""
from repositories.base import BaseRepository


class PasswordResetTokenRepository(BaseRepository):
    TABLE = "password_reset_tokens"
    ID = "token"
    MODEL = "models.password_reset_token.PasswordResetToken"
