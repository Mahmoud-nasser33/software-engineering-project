"""Task model (tasks table). FR-10 to FR-14.

Owner: Member C, D
"""
from db import get_db
from models.base import Model
from datetime import datetime, timedelta, date


class Task(Model):
    TABLE = "tasks"
    ID = "task_id"
    PRIORITIES = ("Low", "Medium", "High")

    @classmethod
    def forStage(cls, stage_id):
        """Returns: list of the stage's tasks, top to bottom (C, Board View)."""
        rows = get_db().execute(
            "SELECT * FROM tasks WHERE stage_id = ? ORDER BY position, task_id", (stage_id,)
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    @classmethod
    def create(cls, stage, created_by, title, description=None, priority="Medium"):
        """Returns: new Task at the TOP of `stage` (B, FR-10).

        `stage` is a Stage and `created_by` a user id. Raises ValueError with a
        readable message for an empty or too long title or an unknown priority.
        Does not commit and does not check the WIP limit: the controller does
        both inside one transaction (the limit check must be in the same
        BEGIN IMMEDIATE as this insert, FR-09).
        """
        title = (title or "").strip()
        if not 1 <= len(title) <= 100:
            raise ValueError("The title is required and can be at most 100 characters.")
        priority = priority or "Medium"
        if priority not in cls.PRIORITIES:
            raise ValueError("Priority must be Low, Medium or High.")
        description = (description or "").strip() or None

        conn = get_db()
        # make room at the top: every card of the stage moves one place down
        conn.execute("UPDATE tasks SET position = position + 1 WHERE stage_id = ?", (stage.stage_id,))
        task_id = conn.execute(
            "INSERT INTO tasks (stage_id, created_by, title, description, priority, position) "
            "VALUES (?, ?, ?, ?, ?, 1)",
            (stage.stage_id, created_by, title, description, priority),
        ).lastrowid
        return cls.get(task_id)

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

    def _reload(self):
        row = get_db().execute("SELECT * FROM tasks WHERE task_id = ?", (self.task_id,)).fetchone()
        for column in row.keys():
            setattr(self, column, row[column])

    def update(self, title, description, priority, due_date=None):
        """Returns: None (D, FR-11, FR-14). Raises ValueError with a readable message."""
        title = (title or "").strip()
        if not 1 <= len(title) <= 100:
            raise ValueError("The title is required and can be at most 100 characters.")
        if priority not in self.PRIORITIES:
            raise ValueError("Priority must be Low, Medium or High.")
        due = (due_date or "").strip() or None
        if due:
            try:
                date.fromisoformat(due)
            except ValueError:
                raise ValueError("Enter a valid due date.")
        description = (description or "").strip() or None
        get_db().execute(
            "UPDATE tasks SET title = ?, description = ?, priority = ?, due_date = ?, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (title, description, priority, due, self.task_id),
        )
        self._reload()

    def block(self, reason):
        """Returns: None (D, FR-11). A Blocked task must have a reason of 1 to 100 characters."""
        reason = (reason or "").strip()
        if not 1 <= len(reason) <= 100:
            raise ValueError("A Blocked task needs a reason of 1 to 100 characters.")
        get_db().execute(
            "UPDATE tasks SET is_blocked = 1, blocked_reason = ?, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (reason, self.task_id),
        )
        self._reload()

    def unblock(self):
        """Returns: None (D, FR-11)."""
        get_db().execute(
            "UPDATE tasks SET is_blocked = 0, blocked_reason = NULL, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (self.task_id,),
        )
        self._reload()

    def delete(self):
        """Returns: None (D, FR-11). The controller checks that the user is the Board Owner."""
        get_db().execute("DELETE FROM tasks WHERE task_id = ?", (self.task_id,))



    def touch(self):
        """Returns: None (D, FR-14). Resets the card's age after a comment, checklist or label change.

        updated_at is NOT changed on purpose: it is the edit-conflict stamp of FR-11.
        """
        get_db().execute("UPDATE tasks SET last_activity_at = CURRENT_TIMESTAMP WHERE task_id = ?", (self.task_id,))
        self._reload()

    @classmethod
    def unassignMember(cls, board_id, user_id):
        """Returns: number of tasks unassigned (D, for B's FR-07 leave / remove member).

        Does not commit: B calls it inside the same transaction that removes the membership.
        """
        cursor = get_db().execute(
            "UPDATE tasks SET assignee_id = NULL, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE assignee_id = ? AND stage_id IN (SELECT stage_id FROM stages WHERE board_id = ?)",
            (user_id, board_id),
        )
        return cursor.rowcount

    def assignableUsers(self):
        """Returns: list of {user_id, name} for the assignee dropdown: the board's Owner and Team Members."""
        rows = get_db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm "
            "JOIN users u ON u.user_id = bm.user_id "
            "JOIN stages s ON s.board_id = bm.board_id "
            "WHERE s.stage_id = ? AND bm.role IN ('owner', 'member') ORDER BY u.name",
            (self.stage_id,),
        ).fetchall()
        return [dict(r) for r in rows]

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
