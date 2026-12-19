"""ChecklistItem model (checklist_items table). FR-15.

Owner: Member D

The rules live here (empty text is ignored, length limit, ticking never moves
the task). All SQL lives in ChecklistRepository (Bonus 1C).
"""
from models.base import Model
from repositories.checklist_repository import ChecklistRepository


class ChecklistItem(Model):
    TABLE = "checklist_items"
    ID = "item_id"
    REPOSITORY = ChecklistRepository
    MAX_LENGTH = 200

    @classmethod
    def forTask(cls, task_id):
        """Returns: list of the task's items in order (D, FR-15)."""
        return ChecklistRepository.for_task(task_id)

    @classmethod
    def add(cls, task_id, text):
        """Returns: the new ChecklistItem at the end of the list, or None when the text is empty."""
        text = (text or "").strip()
        if not text:
            return None
        if len(text) > cls.MAX_LENGTH:
            raise ValueError(f"A checklist item can be at most {cls.MAX_LENGTH} characters.")
        item_id = ChecklistRepository.insert(
            task_id=task_id, text=text, position=ChecklistRepository.next_position(task_id)
        )
        return ChecklistRepository.get(item_id)

    @classmethod
    def progress(cls, task_id):
        """Returns: (done, total) for one task, e.g. (2, 4)."""
        return ChecklistRepository.progress(task_id)

    @classmethod
    def progressForTasks(cls, task_ids):
        """Returns: {task_id: (done, total)} for the cards of a board in ONE query."""
        return ChecklistRepository.progress_for_tasks(task_ids)

    def toggle(self):
        """Returns: None. Ticks or unticks the item. Never touches the task's stage (FR-15)."""
        self.is_done = ChecklistRepository.toggle(self.item_id)

    def edit(self, text):
        """Returns: True if saved, False if the new text is empty (ignored, old text kept)."""
        text = (text or "").strip()
        if not text:
            return False
        if len(text) > self.MAX_LENGTH:
            raise ValueError(f"A checklist item can be at most {self.MAX_LENGTH} characters.")
        ChecklistRepository.update(self.item_id, text=text)
        self.text = text
        return True

    def delete(self):
        """Returns: None. The item leaves the done/total count."""
        ChecklistRepository.delete(self.item_id)
