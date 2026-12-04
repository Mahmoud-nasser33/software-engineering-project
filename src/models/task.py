"""Task model (tasks table). FR-10 to FR-14.

Owner: Member C, D
"""
from models.base import Model


class Task(Model):
    TABLE = "tasks"
    ID = "task_id"

    def moveTo(self, stage):
        """Returns: None (C, FR-13)."""
        raise NotImplementedError("Task.moveTo")

    def assign(self, user):
        """Returns: None (D, FR-12)."""
        raise NotImplementedError("Task.assign")

    def block(self, reason):
        """Returns: None (D, FR-11)."""
        raise NotImplementedError("Task.block")

    def unblock(self):
        """Returns: None (D, FR-11)."""
        raise NotImplementedError("Task.unblock")

    def isOverdue(self):
        """Returns: bool (D, FR-14)."""
        raise NotImplementedError("Task.isOverdue")

    def isStale(self, stale_after_days):
        """Returns: bool (D, FR-14)."""
        raise NotImplementedError("Task.isStale")
