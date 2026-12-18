"""Task details panel.

Owner: Member D (FR-11, FR-12, FR-14; Phase 5: FR-15, FR-16, FR-17)
"""
from flask import flash, jsonify, redirect, render_template, request, session, url_for

from controllers.tasks import tasks_bp
from db import transaction
from models.activity_log import ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.stage import Stage
from models.task import Task
from models.task_dependency import TaskDependency

# TODO (D, Phase 5): checklist, comments and mentions, labels           -> FR-15, FR-16, FR-17


class EditConflict(Exception):
    """Someone else saved the task after this person opened it (FR-11)."""


def _form():
    data = request.get_json(silent=True) if request.is_json else request.form
    return data or {}


def _guard(task_id, need="edit"):
    """Checks login, task, membership and role. Returns (context, None) or (None, error response).

    need: "view" (any member, Viewers too), "edit" (Owner or Team Member), "owner" (Board Owner only).
    """
    # TODO (A): replace with the shared @login_required decorator when it is merged
    user_id = session.get("user_id")
    if user_id is None:
        return None, _reply(401, "Your session has ended. Please log in again.")
    task = Task.get(task_id)
    if task is None:
        return None, _reply(404, "This task no longer exists.")
    board_id = Stage.get(task.stage_id).board_id
    membership = BoardMembership.find(board_id, user_id)
    if membership is None:
        return None, _reply(403, "You are not a member of this board.", board_id)
    if need == "owner" and not membership.isOwner():
        return None, _reply(403, "Only the Board Owner can delete tasks.", board_id)
    if need == "edit" and not membership.canEdit():
        return None, _reply(403, "Viewers cannot change tasks.", board_id)
    board = Board.get(board_id)
    if need != "view" and board.is_archived:
        return None, _reply(409, "This board is archived and read-only.", board_id)
    context = {"user_id": user_id, "task": task, "board": board, "board_id": board_id, "membership": membership}
    return context, None


@tasks_bp.route("/<int:task_id>", methods=["GET"])
def show_task(task_id):
    """The task panel: details, assignee, due date, Blocked state and delete (FR-11, FR-12, FR-14)."""
    ctx, error = _guard(task_id, "view")
    if error:
        return error
    task, membership = ctx["task"], ctx["membership"]
    return render_template(
        "task_details.html",
        task=task, board=ctx["board"], membership=membership, stage=Stage.get(task.stage_id),
        members=task.assignableUsers(), assignee=task.assignee(),
        can_edit=membership.canEdit(), is_owner=membership.isOwner(),
        overdue=task.isOverdue(), due_soon=task.isDueSoon(),
        dependencies=TaskDependency.panelFor(task),  # FR-25 (Member C)
    )


@tasks_bp.route("/<int:task_id>/edit", methods=["POST"])
def edit_task(task_id):
    """FR-11 edit title, description, priority and due date (FR-14).

    The form carries the updated_at it was loaded with. Under the write lock the
    server compares it with the stored value: if they differ, someone else saved
    first and this save is refused instead of silently overwriting their change.
    """
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    data, board_id, user_id = _form(), ctx["board_id"], ctx["user_id"]

    try:
        with transaction(immediate=True):
            task = Task.get(task_id)
            if task is None or str(task.updated_at) != str(data.get("updated_at", "")):
                raise EditConflict()
            task.update(data.get("title"), data.get("description"), data.get("priority"), data.get("due_date"))
            ActivityLog.record(board_id, user_id, "task_edited", f'Edited "{task.title}"', task_id)
    except EditConflict:
        return _reply(409, "Someone else changed this task while you were editing. "
                           "Reload the page to see their version.", board_id, to_task=task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=task_id)

    if task.isOverdue() and not request.is_json:
        flash("The due date is in the past, so this task is now overdue.", "warning")
    return _reply(200, "Task saved.", board_id, to_task=task_id)


@tasks_bp.route("/<int:task_id>/block", methods=["POST"])
def block_task(task_id):
    """FR-11 mark a task Blocked. The reason is required (1 to 100 characters)."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    task, board_id, user_id = ctx["task"], ctx["board_id"], ctx["user_id"]
    try:
        with transaction(immediate=True):
            task.block(_form().get("reason"))
            ActivityLog.record(board_id, user_id, "task_blocked",
                               f'Blocked "{task.title}": {task.blocked_reason}', task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=task_id)
    return _reply(200, "Task marked as Blocked.", board_id, to_task=task_id)


@tasks_bp.route("/<int:task_id>/unblock", methods=["POST"])
def unblock_task(task_id):
    """FR-11 remove the Blocked flag."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    task, board_id, user_id = ctx["task"], ctx["board_id"], ctx["user_id"]
    with transaction(immediate=True):
        task.unblock()
        ActivityLog.record(board_id, user_id, "task_unblocked", f'Unblocked "{task.title}"', task_id)
    return _reply(200, "Task unblocked.", board_id, to_task=task_id)


@tasks_bp.route("/<int:task_id>/delete", methods=["POST"])
def delete_task(task_id):
    """FR-11 delete a task. Only the Board Owner may do it (checked here, not only in the page)."""
    ctx, error = _guard(task_id, "owner")
    if error:
        return error
    task, board_id, user_id = ctx["task"], ctx["board_id"], ctx["user_id"]
    with transaction(immediate=True):
        # log first: the entry keeps the title, and its task_id becomes NULL when the task is deleted
        ActivityLog.record(board_id, user_id, "task_deleted", f'Deleted "{task.title}"', task_id)
        task.delete()
    return _reply(200, "Task deleted.", board_id)


@tasks_bp.route("/<int:task_id>/assign", methods=["POST"])
def assign_task(task_id):
    """FR-12 assign a task to one board member, or clear the assignee (empty value).

    The server checks the role of the person acting AND that the chosen
    assignee is an Owner or Team Member of this board (Task.assign), so a
    forged request cannot assign a stranger or a Viewer.
    """
    data = _form()
    back = task_id if data.get("back") == "task" else None   # the task panel asks to come back to it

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
        return _reply(400, "Choose a board member to assign.", board_id, to_task=back)

    if assignee_id == task.assignee_id:
        return _reply(200, None, board_id, extra={"changed": False}, to_task=back)

    try:
        with transaction(immediate=True):
            task.assign(assignee_id)
            if assignee_id is None:
                details = f'Unassigned "{task.title}"'
            else:
                details = f'Assigned "{task.title}" to {task.assignee().name}'
            ActivityLog.record(board_id, user_id, "task_assigned", details, task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=back)

    message = "Task unassigned." if assignee_id is None else f"Assigned to {task.assignee().name}."
    return _reply(200, message, board_id, extra={"changed": True, "assignee_id": assignee_id}, to_task=back)


def _reply(status, message, board_id=None, extra=None, to_task=None):
    """JSON for scripts; for a normal form: flash, then back to the task panel or the board."""
    if request.is_json:
        body = {"ok": status == 200, "message": message}
        body.update(extra or {})
        return jsonify(body), status
    if message:
        flash(message, "success" if status == 200 else "error")
    if to_task is not None:
        return redirect(url_for("tasks.show_task", task_id=to_task))
    if board_id is None:
        return redirect(url_for("dashboard.home"))
    return redirect(url_for("boards.show_board", board_id=board_id))
