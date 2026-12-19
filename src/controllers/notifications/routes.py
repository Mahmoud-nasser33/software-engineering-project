"""notifications blueprint: FR-22 in-app notifications (bonus).

Owner: Member A
"""
from flask import Blueprint, abort, redirect, render_template, session, url_for

from db import transaction
from decorators import login_required
from models.notification import Notification

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("/")
@login_required
def inbox():
    return render_template("notifications.html", notifications=Notification.forUser(session["user_id"]))


@notifications_bp.route("/<int:notification_id>/open", methods=["POST"])
@login_required
def open_notification(notification_id):
    """Mark one notification read and go to its task, board or the invitations page."""
    note = Notification.get(notification_id)
    if note is None or note.user_id != session["user_id"]:
        abort(404)   # someone else's notification looks the same as a missing one
    with transaction():
        note.markRead()
    if note.kind == "invited" or note.board_id is None:
        return redirect(url_for("boards.my_invitations"))
    if note.task_id is not None:
        return redirect(url_for("tasks.show_task", task_id=note.task_id))
    return redirect(url_for("stages.show_board", board_id=note.board_id))


@notifications_bp.route("/read-all", methods=["POST"])
@login_required
def read_all():
    with transaction():
        Notification.markAllRead(session["user_id"])
    return redirect(url_for("notifications.inbox"))
