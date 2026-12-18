"""Task dependencies on the task panel (FR-25, bonus requirement).

Owner: Member C

The same server-side checks as the rest of the task panel (NFR-02): only the
Board Owner and Team Members can add or remove a link, never on an archived
board. Each change and its activity log entry are saved in one transaction.
"""
from flask import request

from controllers.tasks import tasks_bp
from controllers.tasks.details import _guard, _reply
from db import transaction
from models.activity_log import ActivityLog
from models.task import Task
from models.task_dependency import TaskDependency


@tasks_bp.route("/<int:task_id>/dependencies", methods=["POST"])
def add_dependency(task_id):
    """FR-25: mark the task as waiting for another task of the board (form field or JSON: blocker_id)."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    task = ctx["task"]
    data = (request.get_json(silent=True) if request.is_json else request.form) or {}
    try:
        blocker_id = int(data.get("blocker_id"))
    except (TypeError, ValueError):
        return _reply(400, "Choose the task this one waits for.", ctx["board_id"], to_task=task_id)

    try:
        with transaction(immediate=True):
            TaskDependency.add(task, blocker_id)
            blocker = Task.get(blocker_id)
            ActivityLog.record(ctx["board_id"], ctx["user_id"], "dependency_added",
                               f'"{task.title}" now waits for "{blocker.title}"', task_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), ctx["board_id"], to_task=task_id)
    return _reply(200, f'"{task.title}" now waits for "{blocker.title}".', ctx["board_id"], to_task=task_id)


@tasks_bp.route("/<int:task_id>/dependencies/<int:blocker_id>/delete", methods=["POST"])
def remove_dependency(task_id, blocker_id):
    """FR-25: the task no longer waits for blocker_id."""
    ctx, error = _guard(task_id, "edit")
    if error:
        return error
    task = ctx["task"]
    blocker = Task.get(blocker_id)
    with transaction():
        removed = TaskDependency.remove(task, blocker_id)
        if removed:
            ActivityLog.record(ctx["board_id"], ctx["user_id"], "dependency_removed",
                               f'"{task.title}" no longer waits for "{blocker.title}"', task_id)
    if not removed:
        return _reply(404, "That link no longer exists.", ctx["board_id"], to_task=task_id)
    return _reply(200, f'"{task.title}" no longer waits for "{blocker.title}".', ctx["board_id"], to_task=task_id)
