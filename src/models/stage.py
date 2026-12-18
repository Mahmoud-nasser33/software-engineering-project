"""Stage model (stages table). FR-08, FR-09.

Owner: Member C

A stage is one column of a board. Its order comes from `position` (left to
right), and the rightmost stage is the completion stage (FR-08), so the
completion stage is never stored.

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.

All SQL lives in StageRepository (Bonus 1C); this class keeps the rules.
"""
from models.base import Model
from repositories.stage_repository import StageRepository

MAX_NAME_LENGTH = 40


class Stage(Model):
    TABLE = "stages"
    ID = "stage_id"
    REPOSITORY = StageRepository

    # ---------- queries ----------

    @classmethod
    def forBoard(cls, board_id):
        """Returns: list of the board's stages, left to right."""
        return StageRepository.for_board(board_id)

    def taskCount(self):
        """Returns: int, the number of tasks in this stage."""
        return StageRepository.task_count(self.stage_id)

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
        stage_id = StageRepository.insert(
            board_id=board_id, name=name, position=StageRepository.next_position(board_id), wip_limit=wip_limit
        )
        return cls.get(stage_id)

    def rename(self, name):
        """Returns: None; raises ValueError if the name is empty, too long or taken."""
        name = self._clean_name(name)
        self._check_unique(self.board_id, name, ignore_stage_id=self.stage_id)
        StageRepository.update(self.stage_id, name=name)
        self.name = name

    @classmethod
    def reorder(cls, board_id, stage_ids):
        """Returns: None; stage_ids is every stage of the board in its new order, left to right."""
        current = {s.stage_id for s in cls.forBoard(board_id)}
        if len(stage_ids) != len(current) or set(stage_ids) != current:
            raise ValueError("The new order must list every stage of this board once.")
        StageRepository.set_positions(stage_ids)

    def delete(self):
        """Returns: None; refused while the stage holds tasks or is the board's only stage."""
        count = self.taskCount()
        if count:
            plural = "task" if count == 1 else "tasks"
            raise ValueError(f'"{self.name}" still holds {count} {plural}. Move its {count} {plural} out first.')
        if len(Stage.forBoard(self.board_id)) == 1:
            raise ValueError("A board must keep at least one stage.")
        StageRepository.delete(self.stage_id)

    # ---------- FR-09: WIP limit ----------

    def setWipLimit(self, n):
        """Returns: None; n is None (no limit) or a positive int.

        A limit below the current task count is allowed: the tasks stay and the
        stage simply counts as full (UC-09, 3b). The controller shows the warning.
        """
        self._check_wip_limit(n)
        StageRepository.update(self.stage_id, wip_limit=n)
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
        if StageRepository.name_taken(board_id, name, ignore_stage_id):
            raise ValueError(f'A stage named "{name}" already exists on this board.')

    @staticmethod
    def _check_wip_limit(n):
        if n is None:
            return
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            raise ValueError("WIP limit must be a positive whole number, or empty for no limit.")
