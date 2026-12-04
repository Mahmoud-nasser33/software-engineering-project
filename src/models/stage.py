"""Stage model (stages table). FR-08, FR-09.

Owner: Member C
"""
from models.base import Model


class Stage(Model):
    TABLE = "stages"
    ID = "stage_id"

    def taskCount(self):
        """Returns: int."""
        raise NotImplementedError("Stage.taskCount")

    def isFull(self):
        """Returns: bool: wip_limit is set and taskCount() >= wip_limit."""
        raise NotImplementedError("Stage.isFull")

    def setWipLimit(self, n):
        """Returns: None; n is None (no limit) or a positive int."""
        raise NotImplementedError("Stage.setWipLimit")
