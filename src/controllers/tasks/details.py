"""Task details panel.

Owner: Member D (FR-11, FR-12, FR-14; Phase 5: FR-15, FR-16, FR-17)
"""
from flask import flash, jsonify, redirect, request, session, url_for

from controllers.tasks import tasks_bp
from db import transaction
from models.activity_log import ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.stage import Stage
from models.task import Task

# TODO (D): GET/POST /tasks/<task_id>         edit, block, delete       -> FR-11
# TODO (D, Phase 5): checklist, comments and mentions, labels           -> FR-15, FR-16, FR-17


@tasks_bp.route("/<int:task_id>/assign", methods=["POST"])
def assign_task(task_id):
    """FR-12 assign a task to one board member, or clear the assignee (empty value).

    The server checks the role of the person acting AND that the chosen
    assignee is an Owner or Team Member of this board (Task.assign), so a
    forged request cannot assign a stranger or a Viewer.
    """
    data = request.get_json(silent=True) if request.is_json else request.form
    data = data or {}

    # TODO (A): replace with the shared @login_required decorator when it is merged
    user_id = session.get("user_id")
    if user_id is None:
        return _reply(401, "Your session has ended. Please log in again.")

    task = Task.get(task_id)
    if task is None:
        return _reply(404, "This task no longer exists.")
    board_id = Stage.get(task.stage_id).board_id

    membership = BoardMembership.find(board_id, user_id)
    if membership is None or not membership.canEdit():
        return _reply(403, "Viewers cannot assign tasks.", board_id)

    if Board.get(board_id).is_archived:
        return _reply(409, "This board is archived and read-only.", board_id)

    raw = data.get("assignee_id")
    try:
        assignee_id = None if raw in (None, "") else int(raw)
    except (TypeError, ValueError):
        return _reply(400, "Choose a board member to assign.", board_id)

    if assignee_id == task.assignee_id:
        return _reply(200, None, board_id, extra={"changed": False})

    try:
        with transaction(immediate=True):
            task.assign(assignee_id)
            if assignee_id is None:
                details = f'Unassigned "{task.title}"'
            else:
                details = f'Assigned "{task.title}" to {task.assignee().name}'
            ActivityLog.record(board_id, user_id, "task_assigned", details, task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id)

    message = "Task unassigned." if assignee_id is None else f"Assigned to {task.assignee().name}."
    return _reply(200, message, board_id, extra={"changed": True, "assignee_id": assignee_id})


def _reply(status, message, board_id=None, extra=None):
    """JSON for scripts; flash + redirect back to the board for a normal form."""
    if request.is_json:
        body = {"ok": status == 200, "message": message}
        body.update(extra or {})
        return jsonify(body), status
    if message:
        flash(message, "success" if status == 200 else "error")
    if board_id is None:
        return redirect(url_for("dashboard.home"))
    return redirect(url_for("boards.show_board", board_id=board_id))
