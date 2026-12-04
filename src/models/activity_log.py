"""ActivityLog model (activity_log table). FR-19.

Owner: Member B
"""
from models.base import Model


class ActivityLog(Model):
    TABLE = "activity_log"
    ID = "log_id"

    @classmethod
    def record(cls, board_id, user_id, action_type, details, task_id=None):
        """Returns: adds one entry; entries are never edited or deleted."""
        raise NotImplementedError("ActivityLog.record")
