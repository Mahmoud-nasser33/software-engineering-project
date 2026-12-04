"""ChecklistItem model (checklist_items table). FR-15.

Owner: Member D
"""
from models.base import Model


class ChecklistItem(Model):
    TABLE = "checklist_items"
    ID = "item_id"

    def toggle(self):
        """Returns: None."""
        raise NotImplementedError("ChecklistItem.toggle")
