"""User model (users table). FR-01, FR-03, FR-21.

Owner: Member A
"""
from models.base import Model


class User(Model):
    TABLE = "users"
    ID = "user_id"

    @classmethod
    def register(cls, name, email, password):
        """Returns: new User, password stored as a salted hash."""
        raise NotImplementedError("User.register")

    @classmethod
    def findByEmail(cls, email):
        """Returns: User or None."""
        raise NotImplementedError("User.findByEmail")

    def checkPassword(self, password):
        """Returns: bool."""
        raise NotImplementedError("User.checkPassword")

    def changePassword(self, old, new):
        """Returns: None; raises ValueError if old is wrong."""
        raise NotImplementedError("User.changePassword")

    def setActive(self, flag):
        """Returns: None (FR-21)."""
        raise NotImplementedError("User.setActive")
