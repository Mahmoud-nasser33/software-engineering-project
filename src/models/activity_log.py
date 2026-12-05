"""ActivityLog model (activity_log table). FR-19.

Owner: Member B

The log is append-only: this class only ever INSERTs and SELECTs. The database
also has triggers (schema.sql) that refuse any UPDATE or DELETE of an entry, so
even a bug in another part of the code cannot change the history.

record() does not commit. The controller calls it inside db.transaction(), so
an action and its log entry are saved together or not at all (NFR-04).
"""
from db import get_db
from models.base import Model

PAGE_SIZE = 50      # UC-18: the log shows the latest 50 entries, "Load more" adds 50
MAX_LIMIT = 1000


class ActivityLog(Model):
    TABLE = "activity_log"
    ID = "log_id"

    @classmethod
    def record(cls, board_id, user_id, action_type, details, task_id=None):
        """Returns: None; adds one entry. Entries are never edited or deleted.

        details is the readable message and keeps the task's title, so the
        entry is still understandable after the task is deleted.
        """
        get_db().execute(
            "INSERT INTO activity_log (board_id, user_id, task_id, action_type, details) "
            "VALUES (?, ?, ?, ?, ?)",
            (board_id, user_id, task_id, action_type, details),
        )

    @classmethod
    def forBoard(cls, board_id, user_id=None, action_type=None, limit=PAGE_SIZE):
        """Returns: list of entries of this board, newest first.

        Every entry also has user_name (who did it). user_id and action_type
        are optional filters (UC-18 step 3). limit is how many entries to return.
        """
        limit = max(1, min(int(limit), MAX_LIMIT))
        sql = (
            "SELECT l.*, u.name AS user_name FROM activity_log l "
            "JOIN users u ON u.user_id = l.user_id WHERE l.board_id = ?"
        )
        params = [board_id]
        if user_id is not None:
            sql += " AND l.user_id = ?"
            params.append(user_id)
        if action_type:
            sql += " AND l.action_type = ?"
            params.append(action_type)
        # log_id breaks ties: two entries in the same second keep their real order
        sql += " ORDER BY l.timestamp DESC, l.log_id DESC LIMIT ?"
        params.append(limit)
        return [cls.from_row(r) for r in get_db().execute(sql, params).fetchall()]

    @classmethod
    def countForBoard(cls, board_id, user_id=None, action_type=None):
        """Returns: int, how many entries match the filters (to decide if "Load more" is shown)."""
        sql = "SELECT COUNT(*) FROM activity_log WHERE board_id = ?"
        params = [board_id]
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        if action_type:
            sql += " AND action_type = ?"
            params.append(action_type)
        return get_db().execute(sql, params).fetchone()[0]

    @classmethod
    def actionTypes(cls, board_id):
        """Returns: sorted list of the action types that appear in this board's log (filter dropdown)."""
        rows = get_db().execute(
            "SELECT DISTINCT action_type FROM activity_log WHERE board_id = ? ORDER BY action_type",
            (board_id,),
        ).fetchall()
        return [r[0] for r in rows]

    @classmethod
    def people(cls, board_id):
        """Returns: list of {user_id, name} of everyone who has an entry (filter dropdown)."""
        rows = get_db().execute(
            "SELECT DISTINCT u.user_id, u.name FROM activity_log l "
            "JOIN users u ON u.user_id = l.user_id WHERE l.board_id = ? ORDER BY u.name",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]
