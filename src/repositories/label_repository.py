"""LabelRepository: all SQL for the labels and task_labels tables (Bonus 1C).

Owner: Member D

The Label model (models/label.py) keeps the rules: name and colour checks,
duplicate names reuse the existing label, a label can only be attached to a
task of its own board. This class only loads and saves rows.
"""
from repositories.base import BaseRepository


class LabelRepository(BaseRepository):
    TABLE = "labels"
    ID = "label_id"
    MODEL = "models.label.Label"

    @classmethod
    def for_board(cls, board_id):
        """Returns: the board's labels, A to Z."""
        return cls._all("SELECT * FROM labels WHERE board_id = ? ORDER BY name COLLATE NOCASE", (board_id,))

    @classmethod
    def find_by_name(cls, board_id, name):
        """Returns: the board's label with this name (any letter case), or None."""
        return cls._one("SELECT * FROM labels WHERE board_id = ? AND name = ? COLLATE NOCASE", (board_id, name))

    @classmethod
    def for_tasks(cls, task_ids):
        """Returns: {task_id: [{label_id, name, colour}, ...]} for many tasks in ONE query."""
        task_ids = list(task_ids)
        if not task_ids:
            return {}
        marks = ",".join("?" * len(task_ids))
        rows = cls._db().execute(
            f"SELECT tl.task_id, l.label_id, l.name, l.colour FROM task_labels tl "
            f"JOIN labels l ON l.label_id = tl.label_id WHERE tl.task_id IN ({marks}) "
            f"ORDER BY l.name COLLATE NOCASE", task_ids
        ).fetchall()
        result = {}
        for r in rows:
            result.setdefault(r["task_id"], []).append(
                {"label_id": r["label_id"], "name": r["name"], "colour": r["colour"]}
            )
        return result

    @classmethod
    def board_of_task(cls, task_id):
        """Returns: the board id of a task, or None when the task does not exist."""
        return cls._scalar(
            "SELECT s.board_id FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE t.task_id = ?",
            (task_id,),
        )

    @classmethod
    def attach(cls, task_id, label_id):
        """Returns: True if newly attached, False if the task already had the label."""
        return cls._execute(
            "INSERT OR IGNORE INTO task_labels (task_id, label_id) VALUES (?, ?)", (task_id, label_id)
        ).rowcount == 1

    @classmethod
    def detach(cls, task_id, label_id):
        """Returns: True if the label was on the task and is now removed."""
        return cls._execute(
            "DELETE FROM task_labels WHERE task_id = ? AND label_id = ?", (task_id, label_id)
        ).rowcount == 1
