"""StageRepository: all SQL for the stages table (Bonus 1C).

Owner: Member C

The Stage model (models/stage.py) keeps the rules: name checks, WIP limit
checks, "a board keeps at least one stage", "a stage with tasks cannot be
deleted". This class only loads and saves rows.
"""
from repositories.base import BaseRepository


class StageRepository(BaseRepository):
    TABLE = "stages"
    ID = "stage_id"
    MODEL = "models.stage.Stage"

    @classmethod
    def for_board(cls, board_id):
        """Returns: the board's stages, left to right."""
        return cls._all("SELECT * FROM stages WHERE board_id = ? ORDER BY position, stage_id", (board_id,))

    @classmethod
    def task_count(cls, stage_id):
        """Returns: how many tasks the stage holds (the real total for the WIP counter)."""
        return cls._scalar("SELECT COUNT(*) FROM tasks WHERE stage_id = ?", (stage_id,))

    @classmethod
    def next_position(cls, board_id):
        """Returns: the position for a new stage at the right end of the board."""
        return cls._scalar("SELECT COALESCE(MAX(position), 0) + 1 FROM stages WHERE board_id = ?", (board_id,))

    @classmethod
    def name_taken(cls, board_id, name, ignore_stage_id=None):
        """Returns: True if another stage of the board already has this name (case ignored)."""
        row = cls._db().execute(
            "SELECT 1 FROM stages WHERE board_id = ? AND name = ? COLLATE NOCASE AND stage_id IS NOT ?",
            (board_id, name, ignore_stage_id),
        ).fetchone()
        return row is not None

    @classmethod
    def set_positions(cls, stage_ids):
        """Save a new left-to-right order: stage_ids[0] gets position 1, and so on."""
        for position, stage_id in enumerate(stage_ids, start=1):
            cls._execute("UPDATE stages SET position = ? WHERE stage_id = ?", (position, stage_id))

    @classmethod
    def is_last_of_board(cls, stage_id):
        """Returns: True if the stage is the board's rightmost one, the completion stage (FR-08)."""
        row = cls._db().execute(
            "SELECT s.position = (SELECT MAX(position) FROM stages WHERE board_id = s.board_id) "
            "FROM stages s WHERE s.stage_id = ?",
            (stage_id,),
        ).fetchone()
        return bool(row and row[0])
