"""NotificationRepository: all SQL for the notifications table (Bonus 2, FR-22).

Owner: Member A
"""
from repositories.base import BaseRepository


class NotificationRepository(BaseRepository):
    TABLE = "notifications"
    ID = "notification_id"
    MODEL = "models.notification.Notification"

    @classmethod
    def for_user(cls, user_id, limit):
        """Returns: the user's newest notifications, unread first, with actor_name and board_name."""
        return cls._all(
            "SELECT n.*, a.name AS actor_name, b.name AS board_name "
            "FROM notifications n "
            "LEFT JOIN users a ON a.user_id = n.actor_id "
            "LEFT JOIN boards b ON b.board_id = n.board_id "
            "WHERE n.user_id = ? ORDER BY n.is_read, n.created_at DESC, n.notification_id DESC LIMIT ?",
            (user_id, limit),
        )

    @classmethod
    def mark_all_read(cls, user_id):
        return cls._execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
                            (user_id,)).rowcount

    @classmethod
    def mentioned_ids(cls, comment_id):
        """Returns: the ids of the people a comment mentions (saved by Comment.add, FR-16)."""
        rows = cls._db().execute("SELECT user_id FROM comment_mentions WHERE comment_id = ?",
                                 (comment_id,)).fetchall()
        return [r[0] for r in rows]
