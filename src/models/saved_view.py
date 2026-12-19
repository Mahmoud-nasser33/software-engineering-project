"""SavedView model (saved_views table). Bonus FR-24.

A saved view is a name plus the filter/sort query string of FR-18.
Every query includes user_id, so one user never sees another user's views.

Owner: Member D
"""
import sqlite3
from urllib.parse import parse_qsl, urlencode

from db import get_db


class SavedView:
    MAX_NAME = 40

    @staticmethod
    def cleanName(name):
        name = (name or "").strip()
        if not 1 <= len(name) <= SavedView.MAX_NAME:
            raise ValueError(f"A view name is required and can be at most {SavedView.MAX_NAME} characters.")
        return name

    @staticmethod
    def cleanQuery(query_string):
        """Re-encodes the query so only key=value pairs are stored."""
        return urlencode(parse_qsl(query_string or "", keep_blank_values=False))[:500]

    @staticmethod
    def forUser(user_id, board_id):
        """Returns: the user's own views on this board, A to Z."""
        rows = get_db().execute(
            "SELECT * FROM saved_views WHERE user_id = ? AND board_id = ? ORDER BY name COLLATE NOCASE",
            (user_id, board_id),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def find(view_id, user_id, board_id):
        """Returns: the view as a dict, or None when it is not this user's view on this board."""
        row = get_db().execute(
            "SELECT * FROM saved_views WHERE view_id = ? AND user_id = ? AND board_id = ?",
            (view_id, user_id, board_id),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def create(user_id, board_id, name, query_string):
        """Returns: the new view id. Raises ValueError for a bad or duplicate name."""
        name = SavedView.cleanName(name)
        try:
            return get_db().execute(
                "INSERT INTO saved_views (user_id, board_id, name, query_string) VALUES (?, ?, ?, ?)",
                (user_id, board_id, name, SavedView.cleanQuery(query_string)),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("You already have a view with that name on this board.") from None

    @staticmethod
    def rename(view_id, user_id, board_id, name):
        """Returns: True if renamed, False if it is not the user's view. Raises ValueError on a bad name."""
        name = SavedView.cleanName(name)
        try:
            cursor = get_db().execute(
                "UPDATE saved_views SET name = ? WHERE view_id = ? AND user_id = ? AND board_id = ?",
                (name, view_id, user_id, board_id),
            )
        except sqlite3.IntegrityError:
            raise ValueError("You already have a view with that name on this board.") from None
        return cursor.rowcount == 1

    @staticmethod
    def delete(view_id, user_id, board_id):
        """Returns: True if deleted, False if it is not the user's view."""
        cursor = get_db().execute(
            "DELETE FROM saved_views WHERE view_id = ? AND user_id = ? AND board_id = ?",
            (view_id, user_id, board_id),
        )
        return cursor.rowcount == 1
