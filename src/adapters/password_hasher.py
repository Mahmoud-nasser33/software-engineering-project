"""PasswordHasher: Adapter around werkzeug.security (Bonus 1D, FR-01, NFR-02).

Owner: Member A

The User model asks for hash(password) and verify(stored_hash, password) and
never imports a hashing library itself. WerkzeugPasswordHasher adapts
werkzeug's generate_password_hash / check_password_hash to that interface, so
the algorithm or library can change in this one file (for example to bcrypt or
argon2) without touching the model, and tests can plug in a fake hasher.
"""
from werkzeug.security import check_password_hash, generate_password_hash


class PasswordHasher:
    """The interface the app depends on."""

    def hash(self, password):
        raise NotImplementedError

    def verify(self, stored_hash, password):
        raise NotImplementedError


class WerkzeugPasswordHasher(PasswordHasher):
    """Salted scrypt hashes from werkzeug (werkzeug's default method)."""

    def __init__(self, method="scrypt"):
        self.method = method

    def hash(self, password):
        return generate_password_hash(password, method=self.method)

    def verify(self, stored_hash, password):
        # werkzeug reads the method from the stored hash, so older hashes still verify
        return check_password_hash(stored_hash or "", password or "")


_hasher = WerkzeugPasswordHasher()


def get_hasher():
    return _hasher


def set_hasher(hasher):
    """Swap the hasher (tests, or a future library). Returns the previous one."""
    global _hasher
    previous, _hasher = _hasher, hasher
    return previous
