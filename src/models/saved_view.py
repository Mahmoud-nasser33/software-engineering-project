"""SavedView model (saved_views table). Bonus FR-24.

A saved view is a name plus the filter/sort query string of FR-18.
The rules live here (name check, clean query string, duplicate names).
All SQL lives in SavedViewRepository (Bonus 1C), and every query includes
user_id, so one user never sees another user's views.

Owner: Member D
"""
import sqlite3
from urllib.parse import parse_qsl, urlencode

from repositories.saved_view_repository import SavedViewRepository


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
        return SavedViewRepository.for_user(user_id, board_id)

    @staticmethod
    def find(view_id, user_id, board_id):
        """Returns: the view as a dict, or None when it is not this user's view on this board."""
        return SavedViewRepository.find_own(view_id, user_id, board_id)

    @staticmethod
    def create(user_id, board_id, name, query_string):
        """Returns: the new view id. Raises ValueError for a bad or duplicate name."""
        name = SavedView.cleanName(name)
        try:
            return SavedViewRepository.insert(
                user_id=user_id, board_id=board_id, name=name, query_string=SavedView.cleanQuery(query_string)
            )
        except sqlite3.IntegrityError:
            raise ValueError("You already have a view with that name on this board.") from None

    @staticmethod
    def rename(view_id, user_id, board_id, name):
        """Returns: True if renamed, False if it is not the user's view. Raises ValueError on a bad name."""
        name = SavedView.cleanName(name)
        try:
            return SavedViewRepository.rename_own(view_id, user_id, board_id, name)
        except sqlite3.IntegrityError:
            raise ValueError("You already have a view with that name on this board.") from None

    @staticmethod
    def delete(view_id, user_id, board_id):
        """Returns: True if deleted, False if it is not the user's view."""
        return SavedViewRepository.delete_own(view_id, user_id, board_id)
