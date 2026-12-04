"""Stage model (stages table). FR-08, FR-09.

Owner: Member C

A stage is one column of a board. Its order comes from `position` (left to
right), and the rightmost stage is the completion stage (FR-08), so the
completion stage is never stored.

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.
"""
from db import get_db
from models.base import Model

MAX_NAME_LENGTH = 40


class Stage(Model):
    TABLE = "stages"
    ID = "stage_id"

    # ---------- queries ----------

    @classmethod
    def forBoard(cls, board_id):
        """Returns: list of the board's stages, left to right."""
        rows = get_db().execute(
            "SELECT * FROM stages WHERE board_id = ? ORDER BY position, stage_id", (board_id,)
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    def taskCount(self):
        """Returns: int, the number of tasks in this stage."""
        return get_db().execute(
            "SELECT COUNT(*) FROM tasks WHERE stage_id = ?", (self.stage_id,)
        ).fetchone()[0]

    def isFull(self):
        """Returns: bool: wip_limit is set and taskCount() >= wip_limit (FR-09).

        To make the check safe when two users act at once, call it inside
        db.transaction(immediate=True) together with the write it protects.
        """
        return self.wip_limit is not None and self.taskCount() >= self.wip_limit

    # ---------- FR-08: add, rename, reorder, delete ----------

    @classmethod
    def add(cls, board_id, name, wip_limit=None):
        """Returns: new Stage, placed at the right end of the board."""
        name = cls._clean_name(name)
        cls._check_unique(board_id, name)
        cls._check_wip_limit(wip_limit)
        conn = get_db()
        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM stages WHERE board_id = ?", (board_id,)
        ).fetchone()[0]
        stage_id = conn.execute(
            "INSERT INTO stages (board_id, name, position, wip_limit) VALUES (?, ?, ?, ?)",
            (board_id, name, position, wip_limit),
        ).lastrowid
        return cls.get(stage_id)

    def rename(self, name):
        """Returns: None; raises ValueError if the name is empty, too long or taken."""
        name = self._clean_name(name)
        self._check_unique(self.board_id, name, ignore_stage_id=self.stage_id)
        get_db().execute("UPDATE stages SET name = ? WHERE stage_id = ?", (name, self.stage_id))
        self.name = name

    @classmethod
    def reorder(cls, board_id, stage_ids):
        """Returns: None; stage_ids is every stage of the board in its new order, left to right."""
        current = {s.stage_id for s in cls.forBoard(board_id)}
        if len(stage_ids) != len(current) or set(stage_ids) != current:
            raise ValueError("The new order must list every stage of this board once.")
        conn = get_db()
        for position, stage_id in enumerate(stage_ids, start=1):
            conn.execute("UPDATE stages SET position = ? WHERE stage_id = ?", (position, stage_id))

    def delete(self):
        """Returns: None; refused while the stage holds tasks or is the board's only stage."""
        count = self.taskCount()
        if count:
            plural = "task" if count == 1 else "tasks"
            raise ValueError(f'"{self.name}" still holds {count} {plural}. Move its {count} {plural} out first.')
        if len(Stage.forBoard(self.board_id)) == 1:
            raise ValueError("A board must keep at least one stage.")
        get_db().execute("DELETE FROM stages WHERE stage_id = ?", (self.stage_id,))

    # ---------- FR-09: WIP limit ----------

    def setWipLimit(self, n):
        """Returns: None; n is None (no limit) or a positive int.

        A limit below the current task count is allowed: the tasks stay and the
        stage simply counts as full (UC-09, 3b). The controller shows the warning.
        """
        self._check_wip_limit(n)
        get_db().execute("UPDATE stages SET wip_limit = ? WHERE stage_id = ?", (n, self.stage_id))
        self.wip_limit = n

    # ---------- validation helpers ----------

    @staticmethod
    def _clean_name(name):
        name = (name or "").strip()
        if not name:
            raise ValueError("Stage name is required.")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Stage name can have at most {MAX_NAME_LENGTH} characters.")
        return name

    @staticmethod
    def _check_unique(board_id, name, ignore_stage_id=None):
        taken = get_db().execute(
            "SELECT 1 FROM stages WHERE board_id = ? AND name = ? COLLATE NOCASE AND stage_id IS NOT ?",
            (board_id, name, ignore_stage_id),
        ).fetchone()
        if taken:
            raise ValueError(f'A stage named "{name}" already exists on this board.')

    @staticmethod
    def _check_wip_limit(n):
        if n is None:
            return
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            raise ValueError("WIP limit must be a positive whole number, or empty for no limit.")
