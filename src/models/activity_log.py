"""ActivityLog model (activity_log table). FR-19.

Owner: Member B

The log is append-only: this class only ever INSERTs and SELECTs. The database
also has triggers (schema.sql) that refuse any UPDATE or DELETE of an entry, so
even a bug in another part of the code cannot change the history.

record() does not commit. The controller calls it inside db.transaction(), so
an action and its log entry are saved together or not at all (NFR-04).

All SQL lives in ActivityLogRepository (Bonus 1C).
"""
from models.base import Model
from repositories.activity_log_repository import ActivityLogRepository

PAGE_SIZE = 50      # UC-18: the log shows the latest 50 entries, "Load more" adds 50
MAX_LIMIT = 1000


class ActivityLog(Model):
    TABLE = "activity_log"
    ID = "log_id"
    REPOSITORY = ActivityLogRepository

    @classmethod
    def record(cls, board_id, user_id, action_type, details, task_id=None):
        """Returns: None; adds one entry. Entries are never edited or deleted.

        details is the readable message and keeps the task's title, so the
        entry is still understandable after the task is deleted.
        """
        ActivityLogRepository.insert(board_id=board_id, user_id=user_id, task_id=task_id,
                                     action_type=action_type, details=details)

    @classmethod
    def forBoard(cls, board_id, user_id=None, action_type=None, limit=PAGE_SIZE):
        """Returns: list of entries of this board, newest first.

        Every entry also has user_name (who did it). user_id and action_type
        are optional filters (UC-18 step 3). limit is how many entries to return.
        """
        limit = max(1, min(int(limit), MAX_LIMIT))
        return ActivityLogRepository.for_board(board_id, user_id, action_type, limit)

    @classmethod
    def countForBoard(cls, board_id, user_id=None, action_type=None):
        """Returns: int, how many entries match the filters (to decide if "Load more" is shown)."""
        return ActivityLogRepository.count_for_board(board_id, user_id, action_type)

    @classmethod
    def actionTypes(cls, board_id):
        """Returns: sorted list of the action types that appear in this board's log (filter dropdown)."""
        return ActivityLogRepository.action_types(board_id)

    @classmethod
    def people(cls, board_id):
        """Returns: list of {user_id, name} of everyone who has an entry (filter dropdown)."""
        return ActivityLogRepository.people(board_id)
