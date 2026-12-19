"""ActivityLogRepository: all SQL for the activity_log table (Bonus 1C, FR-19).

Owner: Member B

The log is append-only: this class only INSERTs (generic insert) and SELECTs.
Triggers in schema.sql refuse any UPDATE or DELETE of an entry, so never call
update() or delete() here. user_id and action_type are optional filters.
"""
from repositories.base import BaseRepository


class ActivityLogRepository(BaseRepository):
    TABLE = "activity_log"
    ID = "log_id"
    MODEL = "models.activity_log.ActivityLog"

    @staticmethod
    def _filters(prefix, user_id, action_type):
        sql, params = "", []
        if user_id is not None:
            sql += f" AND {prefix}user_id = ?"
            params.append(user_id)
        if action_type:
            sql += f" AND {prefix}action_type = ?"
            params.append(action_type)
        return sql, params

    @classmethod
    def for_board(cls, board_id, user_id, action_type, limit):
        """Returns: up to `limit` entries of the board, newest first, each with user_name."""
        extra, params = cls._filters("l.", user_id, action_type)
        # log_id breaks ties: two entries in the same second keep their real order
        return cls._all(
            "SELECT l.*, u.name AS user_name FROM activity_log l "
            "JOIN users u ON u.user_id = l.user_id WHERE l.board_id = ?" + extra
            + " ORDER BY l.timestamp DESC, l.log_id DESC LIMIT ?",
            (board_id, *params, limit),
        )

    @classmethod
    def count_for_board(cls, board_id, user_id, action_type):
        extra, params = cls._filters("", user_id, action_type)
        return cls._scalar("SELECT COUNT(*) FROM activity_log WHERE board_id = ?" + extra, (board_id, *params))

    @classmethod
    def action_types(cls, board_id):
        """Returns: the board's distinct action types, A to Z."""
        rows = cls._db().execute(
            "SELECT DISTINCT action_type FROM activity_log WHERE board_id = ? ORDER BY action_type", (board_id,)
        ).fetchall()
        return [r[0] for r in rows]

    @classmethod
    def people(cls, board_id):
        """Returns: [{user_id, name}] of everyone with an entry on the board, A to Z."""
        rows = cls._db().execute(
            "SELECT DISTINCT u.user_id, u.name FROM activity_log l "
            "JOIN users u ON u.user_id = l.user_id WHERE l.board_id = ? ORDER BY u.name",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]
