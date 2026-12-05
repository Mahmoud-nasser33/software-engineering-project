"""Tests for the User model methods behind FR-03 (profile).

Owner: jana
"""
import pytest

from models.user import User


@pytest.fixture
def user(app):
    with app.app_context():
        yield User.register("Jana", "jana@example.com", "password123")


def test_change_password_needs_the_current_password(user):
    with pytest.raises(ValueError):
        user.changePassword("wrong-old", "newpassword1")
    assert user.checkPassword("password123")          # nothing changed


def test_change_password_saves_a_new_hash(user):
    user.changePassword("password123", "newpassword1")
    assert user.checkPassword("newpassword1")
    assert not user.checkPassword("password123")


def test_update_profile_changes_the_name_and_rejects_empty(user):
    user.updateProfile("Jana Ahmed")
    assert User.get(user.user_id).name == "Jana Ahmed"
    with pytest.raises(ValueError):
        user.updateProfile("   ")
        

def test_reset_password_needs_no_old_password_but_checks_length(user):
    with pytest.raises(ValueError):
        user.resetPassword("short")
    user.resetPassword("brandnewpass1")
    assert user.checkPassword("brandnewpass1")