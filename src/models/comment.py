"""Comment model (comments and comment_mentions tables). FR-16.

Owner: Member D

The rules live here (empty and too long comments, which names count as mentions,
only the author may edit or delete). All SQL lives in CommentRepository (Bonus 1C).
"""
import re

from markupsafe import Markup, escape

from models.base import Model
from repositories.comment_repository import CommentRepository


class Comment(Model):
    TABLE = "comments"
    ID = "comment_id"
    REPOSITORY = CommentRepository
    MAX_LENGTH = 1000

    @staticmethod
    def mentionable(board_id):
        """Returns: [{user_id, name}] every member of the board (Viewers too), for the @ list."""
        return CommentRepository.members_of_board(board_id)

    @staticmethod
    def findMentions(content, members):
        """Returns: user ids of the members written as '@Full Name' in `content`.

        Longer names are matched first, so '@Sara Ahmed' is not also read as '@Sara'.
        '@' followed by a non-member matches nothing: it stays plain text.
        """
        text = content
        found = []
        for member in sorted(members, key=lambda m: len(m["name"]), reverse=True):
            pattern = re.compile(r"(?<!\w)@" + re.escape(member["name"]) + r"(?!\w)", re.IGNORECASE)
            if pattern.search(text):
                found.append(member["user_id"])
                text = pattern.sub(lambda m: " " * len(m.group(0)), text)
        return found

    @staticmethod
    def _render(content, names):
        """Returns: safe HTML with each '@Name' wrapped in <span class="mention">."""
        html = str(escape(content))
        if names:
            alternatives = "|".join(re.escape(str(escape(n))) for n in sorted(names, key=len, reverse=True))
            html = re.sub(
                r"(?<!\w)@(?:" + alternatives + r")(?!\w)",
                lambda m: f'<span class="mention">{m.group(0)}</span>',
                html, flags=re.IGNORECASE,
            )
        return Markup(html)

    @staticmethod
    def _clean(content):
        content = (content or "").strip()
        if not content:
            raise ValueError("A comment cannot be empty.")
        if len(content) > Comment.MAX_LENGTH:
            raise ValueError(f"A comment can be at most {Comment.MAX_LENGTH} characters.")
        return content

    @classmethod
    def _saveMentions(cls, comment_id, task_id, author_id, content):
        members = cls.mentionable(CommentRepository.board_of_task(task_id))
        ids = [i for i in cls.findMentions(content, members) if i != author_id]
        CommentRepository.replace_mentions(comment_id, ids)

    @staticmethod
    def _touchTask(task_id):
        from models.task import Task
        Task.get(task_id).touch()   # a comment resets the card's age (FR-14)

    @classmethod
    def forTask(cls, task_id):
        """Returns: list of dicts, oldest first: comment fields + author_name + mentions + html."""
        comments = CommentRepository.for_task(task_id)
        names = CommentRepository.mention_names(c["comment_id"] for c in comments)
        for c in comments:
            c["mentions"] = names.get(c["comment_id"], [])
            c["html"] = cls._render(c["content"], c["mentions"])
        return comments

    @classmethod
    def recentMentionsFor(cls, user_id, limit=5):
        """Returns: the latest `limit` comments that mention the user, newest first (for A's dashboard).

        Only boards the user still belongs to, not archived boards. Own comments are skipped.
        """
        return CommentRepository.recent_mentions_for(user_id, limit)

    @classmethod
    def add(cls, task_id, author_id, content):
        """Returns: the new Comment. Raises ValueError for an empty or too long comment."""
        content = cls._clean(content)
        comment_id = CommentRepository.insert(task_id=task_id, author_id=author_id, content=content)
        cls._saveMentions(comment_id, task_id, author_id, content)
        cls._touchTask(task_id)
        return CommentRepository.get(comment_id)

    def edit(self, content, user_id):
        """Returns: None. Only the author may edit (PermissionError otherwise)."""
        if user_id != self.author_id:
            raise PermissionError("You can only edit your own comments.")
        content = self._clean(content)
        CommentRepository.edit_content(self.comment_id, content)
        self._saveMentions(self.comment_id, self.task_id, self.author_id, content)
        self._touchTask(self.task_id)
        self.content = content

    def delete(self, user_id):
        """Returns: None. Only the author may delete (PermissionError otherwise)."""
        if user_id != self.author_id:
            raise PermissionError("You can only delete your own comments.")
        CommentRepository.delete(self.comment_id)
