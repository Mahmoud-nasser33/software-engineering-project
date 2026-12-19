"""Comment model (comments and comment_mentions tables). FR-16.

Owner: Member D
"""
import re

from markupsafe import Markup, escape

from db import get_db
from models.base import Model


class Comment(Model):
    TABLE = "comments"
    ID = "comment_id"
    MAX_LENGTH = 1000

    @staticmethod
    def mentionable(board_id):
        """Returns: [{user_id, name}] every member of the board (Viewers too), for the @ list."""
        rows = get_db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm JOIN users u ON u.user_id = bm.user_id "
            "WHERE bm.board_id = ? ORDER BY u.name", (board_id,)
        ).fetchall()
        return [dict(r) for r in rows]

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

    @staticmethod
    def _boardOf(task_id):
        return get_db().execute(
            "SELECT s.board_id FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE t.task_id = ?",
            (task_id,),
        ).fetchone()["board_id"]

    @classmethod
    def _saveMentions(cls, comment_id, task_id, author_id, content):
        conn = get_db()
        members = cls.mentionable(cls._boardOf(task_id))
        ids = [i for i in cls.findMentions(content, members) if i != author_id]
        conn.execute("DELETE FROM comment_mentions WHERE comment_id = ?", (comment_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO comment_mentions (comment_id, user_id) VALUES (?, ?)",
            [(comment_id, i) for i in ids],
        )

    @staticmethod
    def _touchTask(task_id):
        from models.task import Task
        Task.get(task_id).touch()   # a comment resets the card's age (FR-14)

    @classmethod
    def forTask(cls, task_id):
        """Returns: list of dicts, oldest first: comment fields + author_name + mentions + html."""
        conn = get_db()
        rows = conn.execute(
            "SELECT c.*, u.name AS author_name FROM comments c JOIN users u ON u.user_id = c.author_id "
            "WHERE c.task_id = ? ORDER BY c.created_at, c.comment_id", (task_id,)
        ).fetchall()
        comments = [dict(r) for r in rows]
        if not comments:
            return comments
        marks = ",".join("?" * len(comments))
        mention_rows = conn.execute(
            f"SELECT cm.comment_id, u.name FROM comment_mentions cm JOIN users u ON u.user_id = cm.user_id "
            f"WHERE cm.comment_id IN ({marks})", [c["comment_id"] for c in comments]
        ).fetchall()
        names = {}
        for r in mention_rows:
            names.setdefault(r["comment_id"], []).append(r["name"])
        for c in comments:
            c["mentions"] = names.get(c["comment_id"], [])
            c["html"] = cls._render(c["content"], c["mentions"])
        return comments

    @classmethod
    def recentMentionsFor(cls, user_id, limit=5):
        """Returns: the latest `limit` comments that mention the user, newest first (for A's dashboard).

        Only boards the user still belongs to, not archived boards. Own comments are skipped.
        """
        rows = get_db().execute(
            "SELECT c.comment_id, c.task_id, c.content, c.created_at, t.title AS task_title, "
            "       b.board_id, b.name AS board_name, u.name AS author_name "
            "FROM comment_mentions cm "
            "JOIN comments c ON c.comment_id = cm.comment_id "
            "JOIN tasks t ON t.task_id = c.task_id "
            "JOIN stages s ON s.stage_id = t.stage_id "
            "JOIN boards b ON b.board_id = s.board_id "
            "JOIN users u ON u.user_id = c.author_id "
            "JOIN board_memberships bm ON bm.board_id = b.board_id AND bm.user_id = cm.user_id "
            "WHERE cm.user_id = ? AND c.author_id != cm.user_id AND b.is_archived = 0 "
            "ORDER BY c.created_at DESC, c.comment_id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def add(cls, task_id, author_id, content):
        """Returns: the new Comment. Raises ValueError for an empty or too long comment."""
        content = cls._clean(content)
        comment_id = get_db().execute(
            "INSERT INTO comments (task_id, author_id, content) VALUES (?, ?, ?)",
            (task_id, author_id, content),
        ).lastrowid
        cls._saveMentions(comment_id, task_id, author_id, content)
        cls._touchTask(task_id)
        return cls.get(comment_id)

    def edit(self, content, user_id):
        """Returns: None. Only the author may edit (PermissionError otherwise)."""
        if user_id != self.author_id:
            raise PermissionError("You can only edit your own comments.")
        content = self._clean(content)
        get_db().execute(
            "UPDATE comments SET content = ?, edited_at = CURRENT_TIMESTAMP WHERE comment_id = ?",
            (content, self.comment_id),
        )
        self._saveMentions(self.comment_id, self.task_id, self.author_id, content)
        self._touchTask(self.task_id)
        self.content = content

    def delete(self, user_id):
        """Returns: None. Only the author may delete (PermissionError otherwise)."""
        if user_id != self.author_id:
            raise PermissionError("You can only delete your own comments.")
        get_db().execute("DELETE FROM comments WHERE comment_id = ?", (self.comment_id,))
