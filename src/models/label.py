"""Label model (labels table). FR-17.

Owner: Member D
"""
from models.base import Model


class Label(Model):
    TABLE = "labels"
    ID = "label_id"

    def rename(self, name):
        """Returns: None."""
        raise NotImplementedError("Label.rename")
