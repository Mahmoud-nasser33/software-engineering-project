"""Label model (labels and task_labels tables). FR-17.

Owner: Member D

The rules live here (name and colour checks, a duplicate name reuses the
label, a label stays on its own board). All SQL lives in LabelRepository (Bonus 1C).
"""
import re

from models.base import Model
from repositories.label_repository import LabelRepository

COLOUR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


class Label(Model):
    TABLE = "labels"
    ID = "label_id"
    REPOSITORY = LabelRepository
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
        return LabelRepository.for_board(board_id)

    @classmethod
    def findByName(cls, board_id, name):
        """Returns: the board's label with this name (any letter case), or None."""
        return LabelRepository.find_by_name(board_id, (name or "").strip())

    @classmethod
    def create(cls, board_id, name, colour):
        """Returns: the new Label, or the EXISTING one when the name is already used on this board."""
        name, colour = cls._clean(name, colour)
        existing = cls.findByName(board_id, name)
        if existing is not None:
            return existing
        label_id = LabelRepository.insert(board_id=board_id, name=name, colour=colour)
        return LabelRepository.get(label_id)

    @classmethod
    def forTasks(cls, task_ids):
        """Returns: {task_id: [ {label_id, name, colour}, ... ]} for a whole board in ONE query."""
        return LabelRepository.for_tasks(task_ids)

    def rename(self, name):
        """Returns: None. Raises ValueError if another label of this board already has the name."""
        name, _ = self._clean(name, self.colour)
        clash = self.findByName(self.board_id, name)
        if clash is not None and clash.label_id != self.label_id:
            raise ValueError("Another label on this board already has that name.")
        LabelRepository.update(self.label_id, name=name)
        self.name = name

    def recolour(self, colour):
        """Returns: None."""
        _, colour = self._clean(self.name, colour)
        LabelRepository.update(self.label_id, colour=colour)
        self.colour = colour

    def delete(self):
        """Returns: None. Its task_labels rows go too (ON DELETE CASCADE)."""
        LabelRepository.delete(self.label_id)

    def attach(self, task_id):
        """Returns: True if newly attached, False if the task already had it."""
        if LabelRepository.board_of_task(task_id) != self.board_id:
            raise ValueError("This label belongs to another board.")
        added = LabelRepository.attach(task_id, self.label_id)
        if added:
            from models.task import Task
            Task.get(task_id).touch()
        return added

    def detach(self, task_id):
        """Returns: True if it was attached and is now removed."""
        removed = LabelRepository.detach(task_id, self.label_id)
        if removed:
            from models.task import Task
            Task.get(task_id).touch()
        return removed
