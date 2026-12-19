"""ChecklistRepository: all SQL for the checklist_items table (Bonus 1C).

Owner: Member D

The ChecklistItem model (models/checklist_item.py) keeps the rules: empty
text is ignored, the length limit, ticking never moves the task. This class
only loads and saves rows.
"""
from repositories.base import BaseRepository


class ChecklistRepository(BaseRepository):
    TABLE = "checklist_items"
    ID = "item_id"
    MODEL = "models.checklist_item.ChecklistItem"

    @classmethod
    def for_task(cls, task_id):
        """Returns: the task's items in order."""
        return cls._all(
            "SELECT * FROM checklist_items WHERE task_id = ? ORDER BY position, item_id", (task_id,)
        )

    @classmethod
    def next_position(cls, task_id):
        """Returns: the position for a new item at the end of the list."""
        return cls._scalar(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM checklist_items WHERE task_id = ?", (task_id,)
        )

    @classmethod
    def progress(cls, task_id):
        """Returns: (done, total) for one task."""
        row = cls._db().execute(
            "SELECT COALESCE(SUM(is_done), 0) AS done, COUNT(*) AS total "
            "FROM checklist_items WHERE task_id = ?", (task_id,)
        ).fetchone()
        return (row["done"], row["total"])

    @classmethod
    def progress_for_tasks(cls, task_ids):
        """Returns: {task_id: (done, total)} for many tasks in ONE grouped query."""
        task_ids = list(task_ids)
        if not task_ids:
            return {}
        marks = ",".join("?" * len(task_ids))
        rows = cls._db().execute(
            f"SELECT task_id, SUM(is_done) AS done, COUNT(*) AS total "
            f"FROM checklist_items WHERE task_id IN ({marks}) GROUP BY task_id", task_ids
        ).fetchall()
        return {r["task_id"]: (r["done"], r["total"]) for r in rows}

    @classmethod
    def toggle(cls, item_id):
        """Flip is_done. Returns: the new value (0 or 1)."""
        cls._execute("UPDATE checklist_items SET is_done = 1 - is_done WHERE item_id = ?", (item_id,))
        return cls._scalar("SELECT is_done FROM checklist_items WHERE item_id = ?", (item_id,))
