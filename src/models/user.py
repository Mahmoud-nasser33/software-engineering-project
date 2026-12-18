"""User model (users table). FR-01, FR-03, FR-21.

Owner: jana
"""
import re
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from models.base import Model

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8


class User(Model):
    TABLE = "users"
    ID = "user_id"

    @classmethod
    def register(cls, name, email, password):
        """Returns: new User, password stored as a salted hash.

        Raises ValueError with a readable message if the input is not valid.
        """
        name = (name or "").strip()
        email = (email or "").strip()
        password = password or ""

        if not name:
            raise ValueError("Name is required.")
        if not EMAIL_PATTERN.match(email):
            raise ValueError("Enter a valid email address.")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError("Password must be at least 8 characters.")
        if cls.findByEmail(email) is not None:
            raise ValueError("This email is already registered.")

        db = get_db()
        try:
            cursor = db.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
            db.commit()
        except sqlite3.IntegrityError:
            # two people registering the same email at the same moment
            raise ValueError("This email is already registered.")
        return cls.get(cursor.lastrowid)

    @classmethod
    def findByEmail(cls, email):
        """Returns: User or None (the match ignores upper/lower case)."""
        row = get_db().execute(
            "SELECT * FROM users WHERE email = ?", ((email or "").strip(),)
        ).fetchone()
        return cls.from_row(row)

    def checkPassword(self, password):
        """Returns: bool."""
        return check_password_hash(self.password_hash, password or "")

    def _save_password(self, new):
        new_hash = generate_password_hash(new)
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE user_id = ?",
                   (new_hash, self.user_id))
        db.commit()
        self.password_hash = new_hash

    def changePassword(self, old, new):
        """Returns: None; raises ValueError if old is wrong or new is too short."""
        if not self.checkPassword(old):
            raise ValueError("Current password is wrong.")
        if len(new or "") < MIN_PASSWORD_LENGTH:
            raise ValueError("Password must be at least 8 characters.")
        self._save_password(new)

    def resetPassword(self, new):
        """Set a new password without the old one (FR-02 reset link).

        Returns: None; raises ValueError if new is too short.
        """
        if len(new or "") < MIN_PASSWORD_LENGTH:
            raise ValueError("Password must be at least 8 characters.")
        self._save_password(new)

    def updateProfile(self, name, avatar=None):
        """Returns: None; raises ValueError if the name is empty.

        avatar is a file name inside static/avatars; None keeps the current one.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Name is required.")

        db = get_db()
        if avatar is None:
            db.execute("UPDATE users SET name = ? WHERE user_id = ?",
                       (name, self.user_id))
        else:
            db.execute("UPDATE users SET name = ?, avatar = ? WHERE user_id = ?",
                       (name, avatar, self.user_id))
            self.avatar = avatar
        db.commit()
        self.name = name

    def setActive(self, flag):
        """Returns: None (FR-21)."""
        raise NotImplementedError("User.setActive")
