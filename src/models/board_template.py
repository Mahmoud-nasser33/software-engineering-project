"""BoardTemplate model (board_templates table). FR-05.

Owner: Member B
"""
from models.base import Model


class BoardTemplate(Model):
    TABLE = "board_templates"
    ID = "template_id"

    def getDefaultStages(self):
        """Returns: list of stage names."""
        raise NotImplementedError("BoardTemplate.getDefaultStages")
