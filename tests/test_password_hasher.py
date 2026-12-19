"""Bonus 1D (Member A): the PasswordHasher Adapter around werkzeug.security."""
import pytest

from adapters.password_hasher import (PasswordHasher, WerkzeugPasswordHasher,
                                      get_hasher, set_hasher)
from db import transaction
from models.user import User


class ReversedHasher(PasswordHasher):
    """A fake library: proves the model only talks to the interface."""

    def hash(self, password):
        return "rev$" + password[::-1]

    def verify(self, stored_hash, password):
        return stored_hash == self.hash(password)


@pytest.fixture
def fake_hasher():
    previous = set_hasher(ReversedHasher())
    yield
    set_hasher(previous)


def test_werkzeug_adapter_salts_and_verifies():
    hasher = WerkzeugPasswordHasher()
    first, second = hasher.hash("password123"), hasher.hash("password123")
    assert first != second and first.startswith("scrypt:")     # salted, never the plain text
    assert hasher.verify(first, "password123")
    assert not hasher.verify(first, "wrong-password")
    assert not hasher.verify(None, "password123")


def test_the_app_uses_the_werkzeug_adapter_by_default():
    assert isinstance(get_hasher(), WerkzeugPasswordHasher)


def test_user_model_works_with_any_hasher(app, fake_hasher):
    with app.app_context():
        with transaction():
            user = User.register("Jana", "jana@example.com", "password123")
        assert User.get(user.user_id).password_hash == "rev$321drowssap"
        assert user.checkPassword("password123")
        with transaction():
            user.changePassword("password123", "newpassword1")
        assert User.get(user.user_id).password_hash == "rev$1drowssapwen"


def test_the_base_interface_cannot_be_used_directly():
    with pytest.raises(NotImplementedError):
        PasswordHasher().hash("x")
    with pytest.raises(NotImplementedError):
        PasswordHasher().verify("x", "x")
