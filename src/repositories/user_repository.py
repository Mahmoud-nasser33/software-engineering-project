"""UserRepository: all SQL for the users table (Bonus 1C, FR-01, FR-03, FR-21).

Owner: Member A

The User model (models/user.py) keeps the rules: email format, password length,
the last active Admin cannot be removed. This class only loads and saves rows.
Writes go through the generic insert / update of BaseRepository.
"""
from repositories.base import BaseRepository


class UserRepository(BaseRepository):
    TABLE = "users"
    ID = "user_id"
    MODEL = "models.user.User"

    @classmethod
    def by_email(cls, email):
        """Returns: the User with this email, or None (the schema makes email COLLATE NOCASE)."""
        return cls.find_one(email=email)

    @classmethod
    def search(cls, text="", active=None, role=None):
        """Returns: accounts whose name or email contains `text`, A to Z by name (FR-21).

        active is True / False / None (any); role is "user" / "admin" / None (any).
        """
        sql = "SELECT * FROM users WHERE 1 = 1"
        params = []
        if text:
            sql += " AND (name LIKE ? OR email LIKE ?)"
            params += ["%" + text + "%", "%" + text + "%"]
        if active is not None:
            sql += " AND is_active = ?"
            params.append(1 if active else 0)
        if role is not None:
            sql += " AND system_role = ?"
            params.append(role)
        return cls._all(sql + " ORDER BY name COLLATE NOCASE", params)

    @classmethod
    def active_admin_count(cls):
        return cls.count(system_role="admin", is_active=1)
