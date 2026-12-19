"""SavedViewRepository: all SQL for the saved_views table (Bonus 1C, FR-24).

Owner: Member D

The SavedView model (models/saved_view.py) keeps the rules: the name check and
the clean query string. Every query here includes user_id, so one user never
sees another user's views. This class only loads and saves rows.
"""
from repositories.base import BaseRepository


class SavedViewRepository(BaseRepository):
    TABLE = "saved_views"
    ID = "view_id"

    @classmethod
    def for_user(cls, user_id, board_id):
        """Returns: the user's own views on this board as dicts, A to Z."""
        rows = cls._db().execute(
            "SELECT * FROM saved_views WHERE user_id = ? AND board_id = ? ORDER BY name COLLATE NOCASE",
            (user_id, board_id),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def find_own(cls, view_id, user_id, board_id):
        """Returns: the view as a dict, or None when it is not this user's view on this board."""
        row = cls._db().execute(
            "SELECT * FROM saved_views WHERE view_id = ? AND user_id = ? AND board_id = ?",
            (view_id, user_id, board_id),
        ).fetchone()
        return dict(row) if row else None

    @classmethod
    def rename_own(cls, view_id, user_id, board_id, name):
        """Returns: True if renamed, False if it is not the user's view. A duplicate name raises IntegrityError."""
        return cls._execute(
            "UPDATE saved_views SET name = ? WHERE view_id = ? AND user_id = ? AND board_id = ?",
            (name, view_id, user_id, board_id),
        ).rowcount == 1

    @classmethod
    def delete_own(cls, view_id, user_id, board_id):
        """Returns: True if deleted, False if it is not the user's view."""
        return cls._execute(
            "DELETE FROM saved_views WHERE view_id = ? AND user_id = ? AND board_id = ?",
            (view_id, user_id, board_id),
        ).rowcount == 1
