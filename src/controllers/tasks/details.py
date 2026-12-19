"""Task details panel.

Owner: Member D (FR-11, FR-12, FR-14; Phase 5: FR-15, FR-16, FR-17)
"""
from flask import flash, jsonify, redirect, render_template, request, session, url_for

from controllers.tasks import tasks_bp
from db import transaction
from models.activity_log import ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.checklist_item import ChecklistItem
from models.comment import Comment
from models.label import Label
from models.notification import Notification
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


def _log(ctx, action_type, details):
    ActivityLog.record(ctx["board_id"], ctx["user_id"], action_type, details, ctx["task"].task_id)


@tasks_bp.route("/<int:task_id>", methods=["GET"])
def show_task(task_id):
    """The task panel: details, assignee, due date, Blocked, checklist, labels, comments and delete."""
    ctx, error = _guard(task_id, "view")
    if error:
        return error
    task, membership, board_id = ctx["task"], ctx["membership"], ctx["board_id"]

    task_labels = Label.forTasks([task_id]).get(task_id, [])
    attached = {label["label_id"] for label in task_labels}
    return render_template(
        "task_details.html",
        task=task, board=ctx["board"], membership=membership, stage=Stage.get(task.stage_id),
        members=task.assignableUsers(), assignee=task.assignee(),
        can_edit=membership.canEdit(), is_owner=membership.isOwner(),
        overdue=task.isOverdue(), due_soon=task.isDueSoon(),
        checklist=ChecklistItem.forTask(task_id), progress=ChecklistItem.progress(task_id),
        task_labels=task_labels,
        available_labels=[lb for lb in Label.forBoard(board_id) if lb.label_id not in attached],
        comments=Comment.forTask(task_id), current_user_id=ctx["user_id"],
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
            Notification.assigned(task, board_id, user_id)   # FR-22
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=back)

    message = "Task unassigned." if assignee_id is None else f"Assigned to {task.assignee().name}."
    return _reply(200, message, board_id, extra={"changed": True, "assignee_id": assignee_id}, to_task=back)


# ---------------------------------------------------------------------------
# FR-15 Checklists
# ---------------------------------------------------------------------------
def _item_of(task_id, item_id):
    item = ChecklistItem.get(item_id)
    return item if item is not None and item.task_id == task_id else None


@tasks_bp.route("/<int:task_id>/checklist", methods=["POST"])
def add_checklist_item(task_id):
    """FR-15 add an item. An empty item is ignored (no error, nothing saved)."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    task, board_id = ctx["task"], ctx["board_id"]
    try:
        with transaction(immediate=True):
            item = ChecklistItem.add(task_id, _form().get("text"))
            if item is not None:
                task.touch()
                _log(ctx, "checklist_added", f'Added checklist item "{item.text}" to "{task.title}"')
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=task_id)
    if item is None:
        return _reply(200, None, board_id, extra={"changed": False}, to_task=task_id)
    return _reply(200, "Checklist item added.", board_id, extra={"changed": True, "item_id": item.item_id},
                  to_task=task_id)


@tasks_bp.route("/<int:task_id>/checklist/<int:item_id>/toggle", methods=["POST"])
def toggle_checklist_item(task_id, item_id):
    """FR-15 tick or untick. The task is never moved, even when every item is done."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    item = _item_of(task_id, item_id)
    if item is None:
        return _reply(404, "This checklist item no longer exists.", ctx["board_id"], to_task=task_id)
    with transaction(immediate=True):
        item.toggle()
        ctx["task"].touch()
        state = "Ticked" if item.is_done else "Unticked"
        _log(ctx, "checklist_toggled", f'{state} "{item.text}" on "{ctx["task"].title}"')
    done, total = ChecklistItem.progress(task_id)
    return _reply(200, None, ctx["board_id"], extra={"is_done": bool(item.is_done), "done": done, "total": total},
                  to_task=task_id)


@tasks_bp.route("/<int:task_id>/checklist/<int:item_id>/edit", methods=["POST"])
def edit_checklist_item(task_id, item_id):
    """FR-15 / UC-12 change the text of an item. Empty text is ignored and the old text is kept."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    item = _item_of(task_id, item_id)
    if item is None:
        return _reply(404, "This checklist item no longer exists.", ctx["board_id"], to_task=task_id)
    try:
        with transaction(immediate=True):
            if item.edit(_form().get("text")):
                ctx["task"].touch()
                _log(ctx, "checklist_edited", f'Edited a checklist item on "{ctx["task"].title}"')
    except ValueError as rejected:
        return _reply(400, str(rejected), ctx["board_id"], to_task=task_id)
    return _reply(200, None, ctx["board_id"], to_task=task_id)


@tasks_bp.route("/<int:task_id>/checklist/<int:item_id>/delete", methods=["POST"])
def delete_checklist_item(task_id, item_id):
    """FR-15 delete an item; it leaves the done/total count."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    item = _item_of(task_id, item_id)
    if item is None:
        return _reply(404, "This checklist item no longer exists.", ctx["board_id"], to_task=task_id)
    with transaction(immediate=True):
        item.delete()
        ctx["task"].touch()
        _log(ctx, "checklist_removed", f'Removed checklist item "{item.text}" from "{ctx["task"].title}"')
    return _reply(200, "Checklist item deleted.", ctx["board_id"], to_task=task_id)


# ---------------------------------------------------------------------------
# FR-16 Comments and @mentions
# ---------------------------------------------------------------------------
def _comment_of(task_id, comment_id):
    comment = Comment.get(comment_id)
    return comment if comment is not None and comment.task_id == task_id else None


@tasks_bp.route("/<int:task_id>/mentionable", methods=["GET"])
def mentionable_members(task_id):
    """JSON list of the board's members for the '@' dropdown (static/js/mentions.js)."""
    ctx, error = _guard(task_id, "view")
    if error:
        return error
    return jsonify({"members": Comment.mentionable(ctx["board_id"])})


@tasks_bp.route("/<int:task_id>/comments", methods=["POST"])
def add_comment(task_id):
    """FR-16 add a comment (Owner or Team Member). Mentions of members are saved with it."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    try:
        with transaction(immediate=True):
            comment = Comment.add(task_id, ctx["user_id"], _form().get("content"))
            Notification.mentioned(comment, ctx["task"], ctx["board_id"])   # FR-22
            _log(ctx, "comment_added", f'Commented on "{ctx["task"].title}"')
    except ValueError as rejected:
        return _reply(400, str(rejected), ctx["board_id"], to_task=task_id)
    return _reply(200, "Comment added.", ctx["board_id"], extra={"comment_id": comment.comment_id},
                  to_task=task_id)


@tasks_bp.route("/<int:task_id>/comments/<int:comment_id>/edit", methods=["POST"])
def edit_comment(task_id, comment_id):
    """FR-16 edit a comment. Only its author may (the server refuses everybody else)."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    comment = _comment_of(task_id, comment_id)
    if comment is None:
        return _reply(404, "This comment no longer exists.", ctx["board_id"], to_task=task_id)
    try:
        with transaction(immediate=True):
            comment.edit(_form().get("content"), ctx["user_id"])
            _log(ctx, "comment_edited", f'Edited a comment on "{ctx["task"].title}"')
    except PermissionError as refused:
        return _reply(403, str(refused), ctx["board_id"], to_task=task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), ctx["board_id"], to_task=task_id)
    return _reply(200, "Comment updated.", ctx["board_id"], to_task=task_id)


@tasks_bp.route("/<int:task_id>/comments/<int:comment_id>/delete", methods=["POST"])
def delete_comment(task_id, comment_id):
    """FR-16 delete a comment. Only its author may."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    comment = _comment_of(task_id, comment_id)
    if comment is None:
        return _reply(404, "This comment no longer exists.", ctx["board_id"], to_task=task_id)
    try:
        with transaction(immediate=True):
            comment.delete(ctx["user_id"])
            _log(ctx, "comment_deleted", f'Deleted a comment on "{ctx["task"].title}"')
    except PermissionError as refused:
        return _reply(403, str(refused), ctx["board_id"], to_task=task_id)
    return _reply(200, "Comment deleted.", ctx["board_id"], to_task=task_id)


# ---------------------------------------------------------------------------
# FR-17 Labels on a task
# ---------------------------------------------------------------------------
@tasks_bp.route("/<int:task_id>/labels", methods=["POST"])
def add_task_label(task_id):
    """FR-17 / UC-13 put a label on the task: pick an existing one (label_id) or give name + colour."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    data, board_id = _form(), ctx["board_id"]
    try:
        with transaction(immediate=True):
            if data.get("label_id"):
                label = Label.get(int(data["label_id"]))
                if label is None or label.board_id != board_id:
                    raise ValueError("This label does not exist on this board.")
            else:
                label = Label.create(board_id, data.get("name"), data.get("colour"))
            if label.attach(task_id):
                _log(ctx, "label_added", f'Added label "{label.name}" to "{ctx["task"].title}"')
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id, to_task=task_id)
    return _reply(200, None, board_id, extra={"label_id": label.label_id}, to_task=task_id)


@tasks_bp.route("/<int:task_id>/labels/<int:label_id>/remove", methods=["POST"])
def remove_task_label(task_id, label_id):
    """FR-17 / UC-13 take a label off the task (the label itself stays on the board)."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    label = Label.get(label_id)
    if label is None or label.board_id != ctx["board_id"]:
        return _reply(404, "This label no longer exists.", ctx["board_id"], to_task=task_id)
    with transaction(immediate=True):
        if label.detach(task_id):
            _log(ctx, "label_removed", f'Removed label "{label.name}" from "{ctx["task"].title}"')
    return _reply(200, None, ctx["board_id"], to_task=task_id)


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
    return redirect(url_for("stages.show_board", board_id=board_id))
