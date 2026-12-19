"""StageController (class diagram, Figure 4.2) and the Board View page.

Owner: Member C. FR-08 stages, FR-09 WIP limits, FR-13 Board View for moving tasks.

These routes have their own blueprint, "stages" (bonus 1A), with the same /boards/...
URLs as before. Endpoint names start with "stages." (see controllers/stages/__init__.py).
"""
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session, url_for

from db import transaction
from models.activity_log import ActivityLog
from models.board import Board
from models.board_export import BoardExport
from models.board_membership import BoardMembership
from models.checklist_item import ChecklistItem
from models.label import Label
from models.stage import Stage
from models.task import Task
from models.task_search import DUE_CHOICES, SORTS, STATUS_CHOICES, TaskSearch
from models.saved_view import SavedView

stages_bp = Blueprint("stages", __name__, url_prefix="/boards")


def _load_board(board_id, owner_only):
    """Check login and the user's role on the board (server side, NFR-02).

    Returns (board, membership); stops the request with 403/404 when not allowed.
    """
    board = Board.get(board_id)
    if board is None:
        abort(404)
    membership = BoardMembership.find(board_id, session["user_id"])
    if membership is None or (owner_only and not membership.isOwner()):
        abort(403)
    return board, membership


def _login_redirect():
    # TODO (A): replace with the shared @login_required decorator when it is merged
    flash("Please log in to continue.", "error")
    return redirect(url_for("dashboard.home"))


# ---------- Board View (FR-13, shows the FR-09 WIP counters) ----------

@stages_bp.route("/<int:board_id>")
def show_board(board_id):
    """Board View (FR-13) with search, filters and sort from the URL (FR-18).

    The WIP counter of each stage always shows the real number of tasks, even
    when the filter hides some of them (UC-17, special requirements).
    """
    if "user_id" not in session:
        return _login_redirect()
    board, membership = _load_board(board_id, owner_only=False)
    search = TaskSearch(request.args, session["user_id"])

    stages = Stage.forBoard(board_id)
    columns = []
    shown = total = 0
    for index, stage in enumerate(stages):
        tasks = search.tasksFor(stage, board.stale_after_days, is_completion_stage=index == len(stages) - 1)
        count = stage.taskCount()
        columns.append({"stage": stage, "tasks": tasks, "count": count,
                        "full": stage.wip_limit is not None and count >= stage.wip_limit})
        shown += len(tasks)
        total += count

        # FR-15 / FR-17: checklist progress and label tags for every card, in two queries for the whole board
    task_ids = [task.task_id for column in columns for task in column["tasks"]]
    progress = ChecklistItem.progressForTasks(task_ids)
    card_labels = Label.forTasks(task_ids)

    return render_template(
        "board.html", board=board, membership=membership, columns=columns,
        can_edit=membership.canEdit() and not board.is_archived,
        search=search, shown=shown, total=total,
        progress=progress, card_labels=card_labels,
        saved_views=SavedView.forUser(session["user_id"], board_id),
        assignees=TaskSearch.assigneeChoices(board_id), labels=TaskSearch.labelChoices(board_id),
        priorities=Task.PRIORITIES, due_choices=DUE_CHOICES, status_choices=STATUS_CHOICES, sorts=SORTS,
    )


@stages_bp.route("/<int:board_id>/export.csv")
def export_csv(board_id):
    """FR-26 (bonus): download the tasks the Board View shows, with the same filters, as CSV.

    Any member may export, a Viewer and an archived board included: exporting changes nothing.
    """
    if "user_id" not in session:
        return _login_redirect()
    board, _membership = _load_board(board_id, owner_only=False)
    export = BoardExport(board, request.args, session["user_id"])
    return Response(export.toCsv(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{export.filename()}"'})


# ---------- Board Settings: stages and WIP limits (FR-08, FR-09) ----------

@stages_bp.route("/<int:board_id>/settings")
def board_settings(board_id):
    if "user_id" not in session:
        return _login_redirect()
    board, membership = _load_board(board_id, owner_only=True)
    return _render_settings(board, membership)


@stages_bp.route("/<int:board_id>/stages", methods=["POST"])
def add_stage(board_id):
    if "user_id" not in session:
        return _login_redirect()
    board, membership = _load_board(board_id, owner_only=True)
    if board.is_archived:
        return _read_only(board_id)
    try:
        wip_limit = _parse_wip_limit(request.form.get("wip_limit"))
        with transaction():
            stage = Stage.add(board_id, request.form.get("name"), wip_limit)
            ActivityLog.record(board_id, session["user_id"], "stage_added", f'Added stage "{stage.name}"')
    except ValueError as error:
        return _render_settings(board, membership, error_for="new", error=str(error)), 400
    flash(f'Stage "{stage.name}" added.', "success")
    return redirect(url_for("stages.board_settings", board_id=board_id))


@stages_bp.route("/<int:board_id>/stages/<int:stage_id>", methods=["POST"])
def update_stage(board_id, stage_id):
    """renameStage() and setWipLimit() from one row of the stages table."""
    if "user_id" not in session:
        return _login_redirect()
    board, membership = _load_board(board_id, owner_only=True)
    stage = _stage_on_board(stage_id, board_id)
    if board.is_archived:
        return _read_only(board_id)
    old_name, old_limit = stage.name, stage.wip_limit
    try:
        wip_limit = _parse_wip_limit(request.form.get("wip_limit"))
        with transaction():
            if (request.form.get("name") or "").strip() != old_name:
                stage.rename(request.form.get("name"))
                ActivityLog.record(board_id, session["user_id"], "stage_renamed",
                                   f'Renamed stage "{old_name}" to "{stage.name}"')
            if wip_limit != old_limit:
                stage.setWipLimit(wip_limit)
                shown = wip_limit if wip_limit is not None else "none"
                ActivityLog.record(board_id, session["user_id"], "wip_limit_changed",
                                   f'Set the WIP limit of "{stage.name}" to {shown}')
    except ValueError as error:
        return _render_settings(board, membership, error_for=stage_id, error=str(error)), 400

    count = stage.taskCount()
    if wip_limit is not None and count > wip_limit:
        # UC-09 3b: allowed, but warn the owner
        flash(f'"{stage.name}" holds {count} tasks, more than its new limit of {wip_limit}. '
              "The tasks stay, but no task can enter until it is below the limit.", "info")
    else:
        flash(f'Stage "{stage.name}" saved.', "success")
    return redirect(url_for("stages.board_settings", board_id=board_id))


@stages_bp.route("/<int:board_id>/stages/<int:stage_id>/move", methods=["POST"])
def reorder_stage(board_id, stage_id):
    """reorderStage(): moves a stage one place left (up) or right (down)."""
    if "user_id" not in session:
        return _login_redirect()
    board, _membership = _load_board(board_id, owner_only=True)
    stage = _stage_on_board(stage_id, board_id)
    if board.is_archived:
        return _read_only(board_id)

    order = [s.stage_id for s in Stage.forBoard(board_id)]
    index = order.index(stage_id)
    step = -1 if request.form.get("direction") == "up" else 1
    if 0 <= index + step < len(order):
        order[index], order[index + step] = order[index + step], order[index]
        with transaction():
            Stage.reorder(board_id, order)
            ActivityLog.record(board_id, session["user_id"], "stage_reordered",
                               f'Moved stage "{stage.name}" {"left" if step < 0 else "right"}')
    return redirect(url_for("stages.board_settings", board_id=board_id))


@stages_bp.route("/<int:board_id>/stages/<int:stage_id>/delete", methods=["POST"])
def delete_stage(board_id, stage_id):
    if "user_id" not in session:
        return _login_redirect()
    board, membership = _load_board(board_id, owner_only=True)
    stage = _stage_on_board(stage_id, board_id)
    if board.is_archived:
        return _read_only(board_id)
    try:
        with transaction():
            stage.delete()
            ActivityLog.record(board_id, session["user_id"], "stage_deleted", f'Deleted stage "{stage.name}"')
    except ValueError as error:
        return _render_settings(board, membership, error_for=stage_id, error=str(error)), 400
    flash(f'Stage "{stage.name}" deleted.', "success")
    return redirect(url_for("stages.board_settings", board_id=board_id))


# ---------- helpers ----------

def _stage_on_board(stage_id, board_id):
    stage = Stage.get(stage_id)
    if stage is None or stage.board_id != board_id:
        abort(404)
    return stage


def _parse_wip_limit(text):
    """Form text to a WIP limit: empty means no limit (UC-09)."""
    text = (text or "").strip()
    if not text:
        return None
    if not text.isdigit() or int(text) == 0:
        raise ValueError("WIP limit must be a positive whole number, or empty for no limit.")
    return int(text)


def _read_only(board_id):
    flash("This board is archived and read-only.", "error")
    return redirect(url_for("stages.board_settings", board_id=board_id))


def _render_settings(board, membership, error_for=None, error=None):
    stages = Stage.forBoard(board.board_id)
    rows = [{"stage": s, "count": s.taskCount()} for s in stages]
    return render_template(
        "board_settings.html", board=board, membership=membership, rows=rows,
        error_for=error_for, error=error, form=request.form,
        labels=Label.forBoard(board.board_id),
    )
