"""Task model (tasks table). FR-10 to FR-14.

Owner: Member C, D

The rules live here (title and priority checks, who may be assigned, the
overdue and stale rules). All SQL lives in TaskRepository (Bonus 1C).
"""
from datetime import datetime, timedelta, date

from models.base import Model
from repositories.task_repository import TaskRepository


class Task(Model):
    TABLE = "tasks"
    ID = "task_id"
    REPOSITORY = TaskRepository
    PRIORITIES = ("Low", "Medium", "High")

    @classmethod
    def forStage(cls, stage_id):
        """Returns: list of the stage's tasks, top to bottom (C, Board View)."""
        return TaskRepository.for_stage(stage_id)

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

        TaskRepository.make_room_at_top(stage.stage_id)
        task_id = TaskRepository.insert(
            stage_id=stage.stage_id, created_by=created_by, title=title,
            description=description, priority=priority, position=1,
        )
        return TaskRepository.get(task_id)

    def _reload(self):
        fresh = TaskRepository.get(self.task_id)
        self.__dict__.update(vars(fresh))

    def moveTo(self, stage, position=0):
        """Returns: None (C, FR-13).

        Puts the task in `stage` at index `position` (0 = top; larger than the
        stage size = bottom), renumbers that stage's cards and resets the card
        age (last_activity_at, FR-14). The WIP and Blocked checks are done by the
        controller before calling this, inside the same transaction (SD-4).
        """
        others = TaskRepository.other_ids_in_stage(stage.stage_id, self.task_id)
        position = max(0, min(position, len(others)))
        others.insert(position, self.task_id)
        TaskRepository.place_in_stage(self.task_id, stage.stage_id)
        TaskRepository.set_positions(others)
        self._reload()

    def assign(self, user):
        """Returns: None (D, FR-12). `user` is a User or a user id; None clears the assignee.

        Only the board's Owner and Team Members can be assigned. The check is done
        here, on the server, so a forged request cannot assign a stranger or a Viewer.
        Assigning counts as card activity, so the card age is reset (FR-14).
        """
        user_id = getattr(user, "user_id", user)
        if user_id is not None:
            role = TaskRepository.role_in_board_of_stage(self.stage_id, user_id)
            if role not in ("owner", "member"):
                raise ValueError("Only the board's Owner and Team Members can be assigned to a task.")
        TaskRepository.set_assignee(self.task_id, user_id)
        self._reload()

    def assignee(self):
        """Returns: the assigned User, or None (D, FR-12)."""
        if getattr(self, "assignee_id", None) is None:
            return None
        from models.user import User
        return User.get(self.assignee_id)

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
        TaskRepository.save_details(self.task_id, title, description, priority, due)
        self._reload()

    def block(self, reason):
        """Returns: None (D, FR-11). A Blocked task must have a reason of 1 to 100 characters."""
        reason = (reason or "").strip()
        if not 1 <= len(reason) <= 100:
            raise ValueError("A Blocked task needs a reason of 1 to 100 characters.")
        TaskRepository.set_blocked(self.task_id, reason)
        self._reload()

    def unblock(self):
        """Returns: None (D, FR-11)."""
        TaskRepository.clear_blocked(self.task_id)
        self._reload()

    def delete(self):
        """Returns: None (D, FR-11). The controller checks that the user is the Board Owner."""
        TaskRepository.delete(self.task_id)

    def touch(self):
        """Returns: None (D, FR-14). Resets the card's age after a comment, checklist or label change.

        updated_at is NOT changed on purpose: it is the edit-conflict stamp of FR-11.
        """
        TaskRepository.touch(self.task_id)
        self._reload()

    @classmethod
    def unassignMember(cls, board_id, user_id):
        """Returns: number of tasks unassigned (D, for B's FR-07 leave / remove member).

        Does not commit: B calls it inside the same transaction that removes the membership.
        """
        return TaskRepository.unassign_member(board_id, user_id)

    def assignableUsers(self):
        """Returns: list of {user_id, name} for the assignee dropdown: the board's Owner and Team Members."""
        return TaskRepository.assignable_users(self.stage_id)

    def isInCompletionStage(self):
        """True if the task sits in the board's rightmost (completion) stage."""
        return TaskRepository.is_in_completion_stage(self.stage_id)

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
