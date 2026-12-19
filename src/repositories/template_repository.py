"""TemplateRepository: all SQL for the board_templates table (Bonus 1C, FR-05).

Owner: Member B

The four templates are fixed rows from db/seed.sql, so this class only reads.
"""
from repositories.base import BaseRepository


class TemplateRepository(BaseRepository):
    TABLE = "board_templates"
    ID = "template_id"
    MODEL = "models.board_template.BoardTemplate"

    @classmethod
    def all(cls):
        """Returns: every template in the order of the template picker."""
        return cls.find(order_by="template_id")
