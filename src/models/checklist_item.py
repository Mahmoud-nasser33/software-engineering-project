"""ChecklistItem model (checklist_items table). FR-15.

Owner: Member D
"""
from db import get_db
from models.base import Model


class ChecklistItem(Model):
    TABLE = "checklist_items"
    ID = "item_id"
    MAX_LENGTH = 200

    @classmethod
    def forTask(cls, task_id):
        """Returns: list of the task's items in order (D, FR-15)."""
        rows = get_db().execute(
            "SELECT * FROM checklist_items WHERE task_id = ? ORDER BY position, item_id", (task_id,)
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    @classmethod
    def add(cls, task_id, text):
        """Returns: the new ChecklistItem at the end of the list, or None when the text is empty."""
        text = (text or "").strip()
        if not text:
            return None
        if len(text) > cls.MAX_LENGTH:
            raise ValueError(f"A checklist item can be at most {cls.MAX_LENGTH} characters.")
        conn = get_db()
        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM checklist_items WHERE task_id = ?", (task_id,)
        ).fetchone()[0]
        item_id = conn.execute(
            "INSERT INTO checklist_items (task_id, text, position) VALUES (?, ?, ?)",
            (task_id, text, position),
        ).lastrowid
        return cls.get(item_id)

    @classmethod
    def progress(cls, task_id):
        """Returns: (done, total) for one task, e.g. (2, 4)."""
        row = get_db().execute(
            "SELECT COALESCE(SUM(is_done), 0) AS done, COUNT(*) AS total "
            "FROM checklist_items WHERE task_id = ?", (task_id,)
        ).fetchone()
        return (row["done"], row["total"])

    @classmethod
    def progressForTasks(cls, task_ids):
        """Returns: {task_id: (done, total)} for the cards of a board in ONE query."""
        task_ids = list(task_ids)
        if not task_ids:
            return {}
        marks = ",".join("?" * len(task_ids))
        rows = get_db().execute(
            f"SELECT task_id, SUM(is_done) AS done, COUNT(*) AS total "
            f"FROM checklist_items WHERE task_id IN ({marks}) GROUP BY task_id", task_ids
        ).fetchall()
        return {r["task_id"]: (r["done"], r["total"]) for r in rows}

    def toggle(self):
        """Returns: None. Ticks or unticks the item. Never touches the task's stage (FR-15)."""
        conn = get_db()
        conn.execute("UPDATE checklist_items SET is_done = 1 - is_done WHERE item_id = ?", (self.item_id,))
        self.is_done = conn.execute(
            "SELECT is_done FROM checklist_items WHERE item_id = ?", (self.item_id,)
        ).fetchone()["is_done"]

    def edit(self, text):
        """Returns: True if saved, False if the new text is empty (ignored, old text kept)."""
        text = (text or "").strip()
        if not text:
            return False
        if len(text) > self.MAX_LENGTH:
            raise ValueError(f"A checklist item can be at most {self.MAX_LENGTH} characters.")
        get_db().execute("UPDATE checklist_items SET text = ? WHERE item_id = ?", (text, self.item_id))
        self.text = text
        return True

    def delete(self):
        """Returns: None. The item leaves the done/total count."""
        get_db().execute("DELETE FROM checklist_items WHERE item_id = ?", (self.item_id,))
