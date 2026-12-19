"""Board actions on tasks.

Owners: Member B (FR-10 create), Member C (FR-13 move, using the FR-09 WIP check)
"""
from flask import flash, jsonify, redirect, request, session, url_for

from controllers.tasks import tasks_bp
from db import transaction
from decorators import login_required
from models.activity_log import ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.stage import Stage
from models.task import Task
from models.task_dependency import TaskDependency
from models.task_search import PARAMS as SEARCH_PARAMS, TaskSearch


class MoveRejected(Exception):
    """A Kanban rule refused the move (stage full, Blocked task into completion)."""


class StageFull(Exception):
    """The stage has reached its WIP limit, so no new task can be added (FR-09)."""


@tasks_bp.route("", methods=["POST"])
@login_required
def create_task():
    """FR-10 add a task to a stage (form fields or JSON: stage_id, title, description, priority).

    Only the Board Owner and Team Members may add tasks. Inside one BEGIN
    IMMEDIATE transaction the server checks the WIP limit of the stage (UC-10
    step 4), puts the new task at the top of the stage and logs it, so two
    people adding to the last free place at the same moment cannot both succeed.
    """
    data = request.get_json(silent=True) if request.is_json else request.form
    data = data or {}
    user_id = session["user_id"]

    try:
        stage_id = int(data.get("stage_id"))
    except (TypeError, ValueError):
        return _reply(400, "Choose a stage for the new task.")
    stage = Stage.get(stage_id)
    if stage is None:
        return _reply(404, "This stage no longer exists.")
    board_id = stage.board_id

    membership = BoardMembership.find(board_id, user_id)
    if membership is None or not membership.canEdit():
        return _reply(403, "Only the Board Owner and Team Members can add tasks.", board_id)
    if Board.get(board_id).is_archived:
        return _reply(409, "This board is archived and read-only.", board_id)

    try:
        with transaction(immediate=True):
            stage = Stage.get(stage_id)              # read again under the lock
            if stage is None:
                raise ValueError("This stage no longer exists.")
            if stage.isFull():
                raise StageFull(
                    f"{stage.name} is full ({stage.taskCount()}/{stage.wip_limit}). Move a task out first."
                )
            task = Task.create(stage, user_id, data.get("title"), data.get("description"), data.get("priority"))
            ActivityLog.record(board_id, user_id, "task_created", f'Created "{task.title}" in {stage.name}',
                               task.task_id)
    except StageFull as full:
        return _reply(409, str(full), board_id)
    except ValueError as rejected:
        return _reply(400, str(rejected), board_id)

    return _reply(200, f'Task "{task.title}" added to {stage.name}.', board_id, extra={"task_id": task.task_id})


@tasks_bp.route("/<int:task_id>/move", methods=["POST"])
def move_task(task_id):
    """FR-13 move a task, by drag and drop (JSON) or the "Move to..." menu (form).

    Follows SD-4: check the role, then inside one BEGIN IMMEDIATE transaction
    check the WIP limit of the target stage (FR-09) and the Blocked rule
    (FR-11), move the task and log it. If two users take the last free place
    at the same moment, the second one waits for the lock and then finds the
    stage full.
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
        return _reply(403, "Viewers cannot move tasks.", board_id)

    try:
        target_id = int(data.get("stage_id"))
        position = int(data.get("position", 0))
    except (TypeError, ValueError):
        return _reply(400, "Choose a stage to move the task to.", board_id)
    target = Stage.get(target_id)
    if target is None or target.board_id != board_id:
        return _reply(400, "That stage is not on this board.", board_id)

    board = Board.get(board_id)
    if board.is_archived:
        return _reply(409, "This board is archived and read-only.", board_id)

    try:
        with transaction(immediate=True):
            # read again under the lock: another user may have changed the task meanwhile
            task = Task.get(task_id)
            source = Stage.get(task.stage_id)
            if source.stage_id == target.stage_id:
                moved = False                       # UC-14 1a: same stage, no change
            else:
                if target.isFull():
                    raise MoveRejected(
                        f"{target.name} is full ({target.taskCount()}/{target.wip_limit}). Move a task out first."
                    )
                into_completion = board.completionStage().stage_id == target.stage_id
                if task.is_blocked and into_completion:
                    raise MoveRejected("A Blocked task cannot be completed. Unblock it first.")
                waiting_for = TaskDependency.unfinishedBlockers(task) if into_completion else []
                if waiting_for:
                    # FR-25: checked under the same lock as the WIP limit
                    names = ", ".join(f'"{title}"' for title in waiting_for)
                    pronoun = "it" if len(waiting_for) == 1 else "them"
                    raise MoveRejected(f"This task waits for {names}. Finish {pronoun} first.")
                task.moveTo(target, position)
                ActivityLog.record(
                    board_id, user_id, "task_moved",
                    f'Moved "{task.title}" from {source.name} to {target.name}', task_id,
                )
                moved = True
    except MoveRejected as rejected:
        return _reply(409, str(rejected), board_id)

    message = f'Moved "{task.title}" to {target.name}.' if moved else None
    return _reply(200, message, board_id, extra={"moved": moved, "stages": _stage_counts(board_id)})


def _stage_counts(board_id):
    """Real task count and limit of every stage, for the "3/5" WIP counters."""
    return [
        {"stage_id": s.stage_id, "count": s.taskCount(), "wip_limit": s.wip_limit, "full": s.isFull()}
        for s in Stage.forBoard(board_id)
    ]


def _reply(status, message, board_id=None, extra=None):
    """JSON for drag and drop; flash + redirect back to the board for the form."""
    if request.is_json:
        body = {"ok": status == 200, "message": message}
        body.update(extra or {})
        return jsonify(body), status
    if message:
        flash(message, "success" if status == 200 else "error")
    if board_id is None:
        return redirect(url_for("dashboard.home"))
    return redirect(url_for("boards.show_board", board_id=board_id, **_return_filters()))


def _return_filters():
    """The FR-18 filters the "Move to..." form came from (hidden return_* fields).

    They go through TaskSearch, so only known parameters with valid values end
    up in the redirect URL.
    """
    chosen = {key: request.form.get("return_" + key) for key in SEARCH_PARAMS}
    return TaskSearch(chosen, session.get("user_id")).query_args()
