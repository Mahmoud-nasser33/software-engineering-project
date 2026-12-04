"""Task model (tasks table). FR-10 to FR-14.

Owner: Member C, D
"""
from db import get_db
from models.base import Model


class Task(Model):
    TABLE = "tasks"
    ID = "task_id"

    @classmethod
    def forStage(cls, stage_id):
        """Returns: list of the stage's tasks, top to bottom (C, Board View)."""
        rows = get_db().execute(
            "SELECT * FROM tasks WHERE stage_id = ? ORDER BY position, task_id", (stage_id,)
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    def moveTo(self, stage, position=0):
        """Returns: None (C, FR-13).

        Puts the task in `stage` at index `position` (0 = top; larger than the
        stage size = bottom), renumbers that stage's cards and resets the card
        age (last_activity_at, FR-14). The WIP and Blocked checks are done by the
        controller before calling this, inside the same transaction (SD-4).
        """
        conn = get_db()
        others = [r[0] for r in conn.execute(
            "SELECT task_id FROM tasks WHERE stage_id = ? AND task_id != ? ORDER BY position, task_id",
            (stage.stage_id, self.task_id),
        )]
        position = max(0, min(position, len(others)))
        others.insert(position, self.task_id)

        conn.execute(
            "UPDATE tasks SET stage_id = ?, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (stage.stage_id, self.task_id),
        )
        for index, task_id in enumerate(others, start=1):
            conn.execute("UPDATE tasks SET position = ? WHERE task_id = ?", (index, task_id))

        fresh = conn.execute(
            "SELECT stage_id, position, last_activity_at, updated_at FROM tasks WHERE task_id = ?",
            (self.task_id,),
        ).fetchone()
        for column in fresh.keys():
            setattr(self, column, fresh[column])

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
