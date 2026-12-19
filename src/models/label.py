"""Label model (labels and task_labels tables). FR-17.

Owner: Member D
"""
import re

from db import get_db
from models.base import Model

COLOUR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


class Label(Model):
    TABLE = "labels"
    ID = "label_id"
    MAX_NAME = 30

    @staticmethod
    def _clean(name, colour):
        name = (name or "").strip()
        if not 1 <= len(name) <= Label.MAX_NAME:
            raise ValueError(f"A label name is required and can be at most {Label.MAX_NAME} characters.")
        colour = (colour or "").strip()
        if not COLOUR_PATTERN.match(colour):
            raise ValueError("Choose a colour as a hex code such as #E53935.")
        return name, colour.upper()

    @classmethod
    def forBoard(cls, board_id):
        """Returns: list of the board's labels, A to Z (D; used by C's label filter)."""
        rows = get_db().execute(
            "SELECT * FROM labels WHERE board_id = ? ORDER BY name COLLATE NOCASE", (board_id,)
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    @classmethod
    def findByName(cls, board_id, name):
        """Returns: the board's label with this name (any letter case), or None."""
        row = get_db().execute(
            "SELECT * FROM labels WHERE board_id = ? AND name = ? COLLATE NOCASE",
            (board_id, (name or "").strip()),
        ).fetchone()
        return cls.from_row(row) if row else None

    @classmethod
    def create(cls, board_id, name, colour):
        """Returns: the new Label, or the EXISTING one when the name is already used on this board."""
        name, colour = cls._clean(name, colour)
        existing = cls.findByName(board_id, name)
        if existing is not None:
            return existing
        label_id = get_db().execute(
            "INSERT INTO labels (board_id, name, colour) VALUES (?, ?, ?)", (board_id, name, colour)
        ).lastrowid
        return cls.get(label_id)

    @classmethod
    def forTasks(cls, task_ids):
        """Returns: {task_id: [ {label_id, name, colour}, ... ]} for a whole board in ONE query."""
        task_ids = list(task_ids)
        if not task_ids:
            return {}
        marks = ",".join("?" * len(task_ids))
        rows = get_db().execute(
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

    def rename(self, name):
        """Returns: None. Raises ValueError if another label of this board already has the name."""
        name, _ = self._clean(name, self.colour)
        clash = self.findByName(self.board_id, name)
        if clash is not None and clash.label_id != self.label_id:
            raise ValueError("Another label on this board already has that name.")
        get_db().execute("UPDATE labels SET name = ? WHERE label_id = ?", (name, self.label_id))
        self.name = name

    def recolour(self, colour):
        """Returns: None."""
        _, colour = self._clean(self.name, colour)
        get_db().execute("UPDATE labels SET colour = ? WHERE label_id = ?", (colour, self.label_id))
        self.colour = colour

    def delete(self):
        """Returns: None. Its task_labels rows go too (ON DELETE CASCADE)."""
        get_db().execute("DELETE FROM labels WHERE label_id = ?", (self.label_id,))

    def attach(self, task_id):
        """Returns: True if newly attached, False if the task already had it."""
        conn = get_db()
        row = conn.execute(
            "SELECT s.board_id FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE t.task_id = ?",
            (task_id,),
        ).fetchone()
        if row is None or row["board_id"] != self.board_id:
            raise ValueError("This label belongs to another board.")
        added = conn.execute(
            "INSERT OR IGNORE INTO task_labels (task_id, label_id) VALUES (?, ?)", (task_id, self.label_id)
        ).rowcount == 1
        if added:
            from models.task import Task
            Task.get(task_id).touch()
        return added

    def detach(self, task_id):
        """Returns: True if it was attached and is now removed."""
        removed = get_db().execute(
            "DELETE FROM task_labels WHERE task_id = ? AND label_id = ?", (task_id, self.label_id)
        ).rowcount == 1
        if removed:
            from models.task import Task
            Task.get(task_id).touch()
        return removed
