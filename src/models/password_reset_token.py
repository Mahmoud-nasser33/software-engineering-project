"""PasswordResetToken model (password_reset_tokens table). FR-02.

Owner: jana
"""
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from db import get_db
from models.base import Model

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _now_utc():
    """Current UTC time without a time zone, to match SQLite's CURRENT_TIMESTAMP."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PasswordResetToken(Model):
    TABLE = "password_reset_tokens"
    ID = "token"

    @classmethod
    def create(cls, user):
        """Returns: new token valid for RESET_TOKEN_MINUTES (one-time use)."""
        minutes = current_app.config["RESET_TOKEN_MINUTES"]
        token = secrets.token_urlsafe(32)
        expires_at = (_now_utc() + timedelta(minutes=minutes)).strftime(TIME_FORMAT)

        db = get_db()
        db.execute(
            "INSERT INTO password_reset_tokens (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user.user_id, expires_at),
        )
        db.commit()
        return cls.get(token)

    def isValid(self):
        """Returns: bool: not used and not expired."""
        if self.is_used:
            return False
        expires = datetime.strptime(str(self.expires_at)[:19], TIME_FORMAT)
        return _now_utc() < expires

    def markUsed(self):
        """Returns: None."""
        db = get_db()
        db.execute("UPDATE password_reset_tokens SET is_used = 1 WHERE token = ?",
                   (self.token,))
        db.commit()
        self.is_used = 1
