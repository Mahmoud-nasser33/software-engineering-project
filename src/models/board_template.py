"""BoardTemplate model (board_templates table). FR-05.

Owner: Member B

The four templates (Basic, Scrum Sprint, Bug Tracking, Blank) are fixed rows
inserted by db/seed.sql. Users can only choose one, never change it.
All SQL lives in TemplateRepository (Bonus 1C).
"""
import json

from models.base import Model
from repositories.template_repository import TemplateRepository


class BoardTemplate(Model):
    TABLE = "board_templates"
    ID = "template_id"
    REPOSITORY = TemplateRepository

    @classmethod
    def all(cls):
        """Returns: list of all templates in the order of the template picker."""
        return TemplateRepository.all()

    def getDefaultStages(self):
        """Returns: list of stage names, left to right. Blank gives an empty list."""
        return json.loads(self.default_stages)
