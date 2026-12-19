"""TaskRepository: all SQL for the tasks table (Bonus 1C).

Owner: Member C, D

The Task model (models/task.py) keeps the rules: title and priority checks,
who may be assigned, overdue and stale rules. This class only loads and saves rows.
"""
from repositories.base import BaseRepository


class TaskRepository(BaseRepository):
    TABLE = "tasks"
    ID = "task_id"
    MODEL = "models.task.Task"

    @classmethod
    def for_stage(cls, stage_id):
        """Returns: the stage's tasks, top to bottom."""
        return cls._all("SELECT * FROM tasks WHERE stage_id = ? ORDER BY position, task_id", (stage_id,))

    @classmethod
    def make_room_at_top(cls, stage_id):
        """Every card of the stage moves one place down."""
        cls._execute("UPDATE tasks SET position = position + 1 WHERE stage_id = ?", (stage_id,))

    @classmethod
    def other_ids_in_stage(cls, stage_id, task_id):
        """Returns: ids of the stage's other tasks, top to bottom."""
        rows = cls._db().execute(
            "SELECT task_id FROM tasks WHERE stage_id = ? AND task_id != ? ORDER BY position, task_id",
            (stage_id, task_id),
        ).fetchall()
        return [r[0] for r in rows]

    @classmethod
    def place_in_stage(cls, task_id, stage_id):
        """Put the task in the stage and reset its card age and edit stamp."""
        cls._execute(
            "UPDATE tasks SET stage_id = ?, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (stage_id, task_id),
        )

    @classmethod
    def set_positions(cls, task_ids):
        """Save a new top-to-bottom order: task_ids[0] gets position 1, and so on."""
        for position, task_id in enumerate(task_ids, start=1):
            cls._execute("UPDATE tasks SET position = ? WHERE task_id = ?", (position, task_id))

    @classmethod
    def role_in_board_of_stage(cls, stage_id, user_id):
        """Returns: the user's role on the board that owns the stage, or None."""
        row = cls._db().execute(
            "SELECT bm.role FROM board_memberships bm JOIN stages s ON s.board_id = bm.board_id "
            "WHERE s.stage_id = ? AND bm.user_id = ?",
            (stage_id, user_id),
        ).fetchone()
        return row["role"] if row else None

    @classmethod
    def set_assignee(cls, task_id, user_id):
        """Save the assignee (None clears it) and reset the card age and edit stamp."""
        cls._execute(
            "UPDATE tasks SET assignee_id = ?, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (user_id, task_id),
        )

    @classmethod
    def save_details(cls, task_id, title, description, priority, due_date):
        """Save the edited fields and reset the card age and edit stamp."""
        cls._execute(
            "UPDATE tasks SET title = ?, description = ?, priority = ?, due_date = ?, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (title, description, priority, due_date, task_id),
        )

    @classmethod
    def set_blocked(cls, task_id, reason):
        """Mark the task Blocked with a reason."""
        cls._execute(
            "UPDATE tasks SET is_blocked = 1, blocked_reason = ?, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (reason, task_id),
        )

    @classmethod
    def clear_blocked(cls, task_id):
        """Remove the Blocked mark and its reason."""
        cls._execute(
            "UPDATE tasks SET is_blocked = 0, blocked_reason = NULL, "
            "last_activity_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE task_id = ?",
            (task_id,),
        )

    @classmethod
    def touch(cls, task_id):
        """Reset only the card age. updated_at stays, it is the edit-conflict stamp (FR-11)."""
        cls._execute("UPDATE tasks SET last_activity_at = CURRENT_TIMESTAMP WHERE task_id = ?", (task_id,))

    @classmethod
    def unassign_member(cls, board_id, user_id):
        """Returns: how many tasks of this board lost this user as assignee."""
        return cls._execute(
            "UPDATE tasks SET assignee_id = NULL, last_activity_at = CURRENT_TIMESTAMP, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE assignee_id = ? AND stage_id IN (SELECT stage_id FROM stages WHERE board_id = ?)",
            (user_id, board_id),
        ).rowcount

    @classmethod
    def assignable_users(cls, stage_id):
        """Returns: [{user_id, name}] the board's Owner and Team Members, A to Z."""
        rows = cls._db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm "
            "JOIN users u ON u.user_id = bm.user_id "
            "JOIN stages s ON s.board_id = bm.board_id "
            "WHERE s.stage_id = ? AND bm.role IN ('owner', 'member') ORDER BY u.name",
            (stage_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def is_in_completion_stage(cls, stage_id):
        """Returns: True if the stage is the board's rightmost one."""
        row = cls._db().execute(
            "SELECT s.position = (SELECT MAX(position) FROM stages WHERE board_id = s.board_id) AS done "
            "FROM stages s WHERE s.stage_id = ?",
            (stage_id,),
        ).fetchone()
        return bool(row and row["done"])
