"""CommentRepository: all SQL for the comments and comment_mentions tables (Bonus 1C).

Owner: Member D

The Comment model (models/comment.py) keeps the rules: empty and too long comments,
which names count as mentions, who may edit or delete. This class only loads and saves rows.
"""
from repositories.base import BaseRepository


class CommentRepository(BaseRepository):
    TABLE = "comments"
    ID = "comment_id"
    MODEL = "models.comment.Comment"

    @classmethod
    def members_of_board(cls, board_id):
        """Returns: [{user_id, name}] every member of the board (Viewers too), A to Z."""
        rows = cls._db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm JOIN users u ON u.user_id = bm.user_id "
            "WHERE bm.board_id = ? ORDER BY u.name", (board_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def board_of_task(cls, task_id):
        """Returns: the board id of a task, or None when the task does not exist."""
        return cls._scalar(
            "SELECT s.board_id FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE t.task_id = ?",
            (task_id,),
        )

    @classmethod
    def for_task(cls, task_id):
        """Returns: the task's comments as dicts with author_name, oldest first."""
        rows = cls._db().execute(
            "SELECT c.*, u.name AS author_name FROM comments c JOIN users u ON u.user_id = c.author_id "
            "WHERE c.task_id = ? ORDER BY c.created_at, c.comment_id", (task_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def mention_names(cls, comment_ids):
        """Returns: {comment_id: [names of the mentioned members]} in ONE query."""
        comment_ids = list(comment_ids)
        if not comment_ids:
            return {}
        marks = ",".join("?" * len(comment_ids))
        rows = cls._db().execute(
            f"SELECT cm.comment_id, u.name FROM comment_mentions cm JOIN users u ON u.user_id = cm.user_id "
            f"WHERE cm.comment_id IN ({marks}) ORDER BY u.name", comment_ids
        ).fetchall()
        names = {}
        for r in rows:
            names.setdefault(r["comment_id"], []).append(r["name"])
        return names

    @classmethod
    def replace_mentions(cls, comment_id, user_ids):
        """Save exactly these members as the comment's mentions (the old ones are removed)."""
        cls._execute("DELETE FROM comment_mentions WHERE comment_id = ?", (comment_id,))
        cls._db().executemany(
            "INSERT OR IGNORE INTO comment_mentions (comment_id, user_id) VALUES (?, ?)",
            [(comment_id, user_id) for user_id in user_ids],
        )

    @classmethod
    def recent_mentions_for(cls, user_id, limit):
        """Returns: the latest comments that mention the user, newest first.

        Only boards the user still belongs to, not archived boards, and never the user's own comments.
        """
        rows = cls._db().execute(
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
    def edit_content(cls, comment_id, content):
        """Save new text and stamp edited_at."""
        cls._execute(
            "UPDATE comments SET content = ?, edited_at = CURRENT_TIMESTAMP WHERE comment_id = ?",
            (content, comment_id),
        )
