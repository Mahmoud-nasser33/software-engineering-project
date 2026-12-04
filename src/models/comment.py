"""Comment model (comments table). FR-16.

Owner: Member D
"""
from models.base import Model


class Comment(Model):
    TABLE = "comments"
    ID = "comment_id"

    def edit(self, text):
        """Returns: None."""
        raise NotImplementedError("Comment.edit")

    def extractMentions(self):
        """Returns: list of names written after '@'."""
        raise NotImplementedError("Comment.extractMentions")
