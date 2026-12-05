"""Task model (tasks table). FR-10 to FR-14.

Owner: Member C, D
"""
from db import get_db
from models.base import Model
from datetime import datetime, timedelta, date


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
        """Returns: None (D, FR-12). `user` is a User or a user id; None clears the assignee.

        Only the board's Owner and Team Members can be assigned. The check is done
        here, on the server, so a forged request cannot assign a stranger or a Viewer.
        Assigning counts as card activity, so the card age is reset (FR-14).
        """
        user_id = getattr(user, "user_id", user)
        conn = get_db()
        if user_id is not None:
            row = conn.execute(
                "SELECT bm.role FROM board_memberships bm "
                "JOIN stages s ON s.board_id = bm.board_id "
                "WHERE s.stage_id = ? AND bm.user_id = ?",
                (self.stage_id, user_id),
            ).fetchone()
            if row is None or row["role"] not in ("owner", "member"):
                raise ValueError("Only the board's Owner and Team Members can be assigned to a task.")

        conn.execute(
            "UPDATE tasks SET assignee_id = ?, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (user_id, self.task_id),
        )
        fresh = conn.execute(
            "SELECT assignee_id, last_activity_at, updated_at FROM tasks WHERE task_id = ?",
            (self.task_id,),
        ).fetchone()
        for column in fresh.keys():
            setattr(self, column, fresh[column])
    def assignee(self):
        """Returns: the assigned User, or None (D, FR-12)."""
        if getattr(self, "assignee_id", None) is None:
            return None
        from models.user import User
        return User.get(self.assignee_id)
    def assignee(self):
        """Returns: the assigned User, or None (D, FR-12)."""
        if getattr(self, "assignee_id", None) is None:
            return None
        from models.user import User
        return User.get(self.assignee_id)
    
    def block(self, reason):
        """Returns: None (D, FR-11)."""
        raise NotImplementedError("Task.block")

    def unblock(self):
        """Returns: None (D, FR-11)."""
        raise NotImplementedError("Task.unblock")

    def isInCompletionStage(self):
        """True if the task sits in the board's rightmost (completion) stage."""
        row = get_db().execute(
            "SELECT s.position = (SELECT MAX(position) FROM stages WHERE board_id = s.board_id) AS done "
            "FROM stages s WHERE s.stage_id = ?",
            (self.stage_id,),
        ).fetchone()
        return bool(row and row["done"])

    def _due_deadline(self):
        """End of the due day (start of the next day), or None if there is no due date."""
        due = getattr(self, "due_date", None)
        if not due:
            return None
        day = date.fromisoformat(str(due)[:10])
        return datetime.combine(day + timedelta(days=1), datetime.min.time())

    def isOverdue(self, now=None):
        """Returns: bool (D, FR-14). Red card."""
        deadline = self._due_deadline()
        if deadline is None or self.isInCompletionStage():
            return False
        return (now or datetime.now()) >= deadline

    def isDueSoon(self, now=None):
        """Returns: bool (D, FR-14). Amber card: due within the next 24 hours."""
        deadline = self._due_deadline()
        if deadline is None or self.isInCompletionStage():
            return False
        now = now or datetime.now()
        return now < deadline and (deadline - now) <= timedelta(hours=24)

    def isStale(self, stale_after_days, now=None):
        """Returns: bool (D, FR-14). Faded card with a 'Stale' tag."""
        last = getattr(self, "last_activity_at", None)
        if not last or self.isInCompletionStage():
            return False
        last = datetime.fromisoformat(str(last))
        now = now or datetime.utcnow()  # the database stores CURRENT_TIMESTAMP in UTC
        return (now - last) >= timedelta(days=stale_after_days)
    