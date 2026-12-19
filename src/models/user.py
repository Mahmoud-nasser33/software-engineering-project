"""User model (users table). FR-01, FR-03, FR-21.

Owner: jana
"""
import re
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from models.base import Model
from repositories.user_repository import UserRepository

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
ROLES = ("user", "admin")


class User(Model):
    TABLE = "users"
    ID = "user_id"
    REPOSITORY = UserRepository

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

        try:
            user_id = UserRepository.insert(
                name=name, email=email, password_hash=generate_password_hash(password))
        except sqlite3.IntegrityError:
            # two people registering the same email at the same moment
            raise ValueError("This email is already registered.")
        return cls.get(user_id)

    @classmethod
    def findByEmail(cls, email):
        """Returns: User or None (the match ignores upper/lower case)."""
        return UserRepository.by_email((email or "").strip())

    # ---------- FR-21: admin account management ----------

    @classmethod
    def search(cls, text="", status="", role=""):
        """Returns: list of accounts, A to Z by name (FR-21)."""
        active = {"active": True, "deactivated": False}.get(status)
        return UserRepository.search((text or "").strip(), active, role if role in ROLES else None)

    @classmethod
    def activeAdminCount(cls):
        """Returns: how many active accounts have the Admin role."""
        return UserRepository.active_admin_count()

    def _is_last_active_admin(self):
        return (self.system_role == "admin" and bool(self.is_active)
                and self.activeAdminCount() <= 1)

    def setActive(self, flag):
        """Deactivate (False) or reactivate (True) this account.

        Returns: None; raises ValueError if this is the last active Admin.
        """
        if not flag and self._is_last_active_admin():
            raise ValueError("At least one active Admin must remain.")
        UserRepository.update(self.user_id, is_active=1 if flag else 0)
        self.is_active = 1 if flag else 0

    def setRole(self, role):
        """Change the system role to "user" or "admin".

        Returns: None; raises ValueError for another value, or if this is the
        last active Admin and would stop being one.
        """
        if role not in ROLES:
            raise ValueError("Role must be user or admin.")
        if role != "admin" and self._is_last_active_admin():
            raise ValueError("At least one active Admin must remain.")
        UserRepository.update(self.user_id, system_role=role)
        self.system_role = role

    # ---------- FR-01 / FR-02 / FR-03: passwords and profile ----------

    def checkPassword(self, password):
        """Returns: bool."""
        return check_password_hash(self.password_hash, password or "")

    def _save_password(self, new):
        new_hash = generate_password_hash(new)
        UserRepository.update(self.user_id, password_hash=new_hash)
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

        if avatar is None:
            UserRepository.update(self.user_id, name=name)
        else:
            UserRepository.update(self.user_id, name=name, avatar=avatar)
            self.avatar = avatar
        self.name = name
