"""BoardTemplate model (board_templates table). FR-05.

Owner: Member B

The four templates (Basic, Scrum Sprint, Bug Tracking, Blank) are fixed rows
inserted by db/seed.sql. Users can only choose one, never change it.
"""
import json

from db import get_db
from models.base import Model


class BoardTemplate(Model):
    TABLE = "board_templates"
    ID = "template_id"

    @classmethod
    def all(cls):
        """Returns: list of all templates in the order of the template picker."""
        rows = get_db().execute("SELECT * FROM board_templates ORDER BY template_id").fetchall()
        return [cls.from_row(r) for r in rows]

    def getDefaultStages(self):
        """Returns: list of stage names, left to right. Blank gives an empty list."""
        return json.loads(self.default_stages)
