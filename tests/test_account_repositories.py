"""Bonus 1C (Member A): UserRepository and PasswordResetTokenRepository.

The rules are tested through the models in test_auth.py, test_admin_users.py,
test_profile_model.py and test_reset_*.py; these tests check the SQL itself.
"""
import pytest

from db import transaction
from models.password_reset_token import PasswordResetToken
from models.user import User
from repositories.password_reset_token_repository import PasswordResetTokenRepository
from repositories.user_repository import UserRepository


@pytest.fixture
def people(app):
    with app.app_context():
        with transaction():
            mona = User.register("Mona Adel", "mona@example.com", "password123")
            omar = User.register("Omar Ali", "omar@example.com", "password123")
            boss = User.register("Boss", "boss@example.com", "password123")
            boss.setRole("admin")
            omar.setActive(False)
        yield mona, omar, boss


def test_by_email_ignores_case_and_returns_a_user(people):
    found = UserRepository.by_email("MONA@Example.com")
    assert isinstance(found, User) and found.name == "Mona Adel"
    assert UserRepository.by_email("nobody@example.com") is None


def test_search_combines_text_status_and_role(people):
    assert [u.name for u in UserRepository.search()] == ["Boss", "Mona Adel", "Omar Ali"]
    assert [u.name for u in UserRepository.search("ali")] == ["Omar Ali"]
    assert [u.name for u in UserRepository.search(active=False)] == ["Omar Ali"]
    assert [u.name for u in UserRepository.search(role="admin")] == ["Boss"]


def test_active_admin_count_counts_only_active_admins(people):
    _mona, _omar, boss = people
    assert UserRepository.active_admin_count() == 1
    UserRepository.update(boss.user_id, is_active=0)
    assert UserRepository.active_admin_count() == 0


def test_token_is_saved_and_marked_used_through_the_repository(people):
    mona = people[0]
    with transaction():
        token = PasswordResetToken.create(mona)
    row = PasswordResetTokenRepository.get(token.token)
    assert row.user_id == mona.user_id and not row.is_used
    with transaction():
        token.markUsed()
    assert PasswordResetTokenRepository.get(token.token).is_used == 1


def test_a_failed_reset_saves_neither_the_password_nor_the_used_token(people):
    mona = people[0]
    with transaction():
        token = PasswordResetToken.create(mona)
    with pytest.raises(RuntimeError):
        with transaction():
            mona.resetPassword("brandnewpass1")
            token.markUsed()
            raise RuntimeError("disk full")
    assert User.get(mona.user_id).checkPassword("password123")
    assert PasswordResetToken.get(token.token).isValid()
