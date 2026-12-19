"""Notification model (notifications table). FR-22, bonus.

Owner: Member A

A notification tells one user that someone else assigned them a task,
mentioned them in a comment or invited them to a board. Nobody is notified of
their own action. Notifications are private: only their user can see or read
them. The controller that performs the action calls one of the three
constructors inside its transaction, so the action and its notification are
saved together (NFR-04).
"""
from models.base import Model
from repositories.notification_repository import NotificationRepository

PAGE_SIZE = 50


class Notification(Model):
    TABLE = "notifications"
    ID = "notification_id"
    REPOSITORY = NotificationRepository

    @classmethod
    def _send(cls, user_id, actor_id, kind, message, board_id, task_id=None):
        if user_id is None or user_id == actor_id:
            return None
        return NotificationRepository.insert(user_id=user_id, actor_id=actor_id, kind=kind,
                                             message=message, board_id=board_id, task_id=task_id)

    @classmethod
    def assigned(cls, task, board_id, actor_id):
        """Tell the new assignee of `task` (no one when it was unassigned or self-assigned)."""
        return cls._send(task.assignee_id, actor_id, "assigned",
                         f'assigned you "{task.title}"', board_id, task.task_id)

    @classmethod
    def mentioned(cls, comment, task, board_id):
        """Tell every member the new comment mentions. Returns: how many were told."""
        ids = NotificationRepository.mentioned_ids(comment.comment_id)
        for user_id in ids:
            cls._send(user_id, comment.author_id, "mentioned",
                      f'mentioned you on "{task.title}"', board_id, task.task_id)
        return len(ids)

    @classmethod
    def invited(cls, invitation, board_name):
        return cls._send(invitation.invitee_id, invitation.inviter_id, "invited",
                         f'invited you to "{board_name}"', invitation.board_id)

    @classmethod
    def forUser(cls, user_id, limit=PAGE_SIZE):
        return NotificationRepository.for_user(user_id, limit)

    @classmethod
    def unreadCount(cls, user_id):
        return NotificationRepository.count(user_id=user_id, is_read=0)

    @classmethod
    def markAllRead(cls, user_id):
        return NotificationRepository.mark_all_read(user_id)

    def markRead(self):
        NotificationRepository.update(self.notification_id, is_read=1)
        self.is_read = 1
