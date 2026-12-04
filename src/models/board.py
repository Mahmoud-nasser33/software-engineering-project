"""Board model (boards table). FR-04.

Owner: Member B
"""
from models.base import Model


class Board(Model):
    TABLE = "boards"
    ID = "board_id"

    @classmethod
    def create(cls, name, description, template_id, owner):
        """Returns: new Board."""
        raise NotImplementedError("Board.create")

    def archive(self):
        """Returns: None."""
        raise NotImplementedError("Board.archive")

    def restore(self):
        """Returns: None."""
        raise NotImplementedError("Board.restore")

    def completionStage(self):
        """Returns: Stage with the highest position (the rightmost)."""
        raise NotImplementedError("Board.completionStage")

    def delete(self):
        """Returns: None."""
        raise NotImplementedError("Board.delete")
