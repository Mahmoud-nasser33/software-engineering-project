"""Tests for the PasswordResetToken model (FR-02).

Owner: jana
"""
import pytest

from db import get_db
from models.password_reset_token import PasswordResetToken
from models.user import User


@pytest.fixture
def user(app):
    with app.app_context():
        yield User.register("Jana", "jana@example.com", "password123")


def test_new_token_is_valid(user):
    token = PasswordResetToken.create(user)
    assert token.isValid()
    assert len(token.token) >= 32


def test_token_cannot_be_used_twice(user):
    token = PasswordResetToken.create(user)
    token.markUsed()
    assert not PasswordResetToken.get(token.token).isValid()


def test_expired_token_is_not_valid(user):
    token = PasswordResetToken.create(user)
    db = get_db()
    db.execute("UPDATE password_reset_tokens SET expires_at = '2000-01-01 00:00:00' WHERE token = ?",
               (token.token,))
    db.commit()
    assert not PasswordResetToken.get(token.token).isValid()
