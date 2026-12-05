"""boards blueprint: boards, templates, invitations, members, stages and WIP limits.

Owners: Member B (FR-04, FR-05, FR-19, Phase 5: FR-06, FR-07), Member C (FR-08, FR-09)

Every route here is protected on the server with the shared decorators
(login_required, board_role), not only by hiding buttons in the page (NFR-02).
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from db import transaction
from decorators import board_role, login_required
from models.activity_log import MAX_LIMIT, PAGE_SIZE, ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.board_template import BoardTemplate

boards_bp = Blueprint("boards", __name__, url_prefix="/boards")

# TODO (B, Phase 5): /<board_id>/members, invitations                -> FR-06, FR-07
# TODO (C): /<board_id>/settings stages: add, rename, reorder, delete -> FR-08
# TODO (C): stage WIP limit, stale threshold                         -> FR-09, FR-14


def _board_or_404(board_id):
    board = Board.get(board_id)
    if board is None:
        abort(404)
    return board


def _int_or_none(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


# ---------- FR-04: the user's boards ----------

@boards_bp.route("/")
@login_required
def list_boards():
    """All boards the user belongs to, with their role on each."""
    return render_template("board_list.html", boards=Board.forUser(session["user_id"]))


# ---------- FR-04 / FR-05: create a board from a template (SD-2) ----------

@boards_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_board():
    """createBoard(): validate, then in ONE transaction create the board, the Owner
    membership and the template's stages, and log it. Any error saves nothing."""
    templates = BoardTemplate.all()
    form = {"name": "", "description": "", "template_id": templates[0].template_id if templates else None}
    errors = {}

    if request.method == "POST":
        form = {
            "name": request.form.get("name", "").strip(),
            "description": request.form.get("description", "").strip(),
            "template_id": _int_or_none(request.form.get("template_id")),
        }
        try:
            with transaction():
                board = Board.create(form["name"], form["description"], form["template_id"], session["user_id"])
                template = BoardTemplate.get(board.template_id)
                ActivityLog.record(
                    board.board_id, session["user_id"], "board_created",
                    f'Created the board "{board.name}" from the {template.name} template',
                )
        except ValueError as error:
            field = "template" if "template" in str(error).lower() else "name"
            errors[field] = str(error)
            return render_template("new_board.html", templates=templates, form=form, errors=errors), 400

        flash(f'Board "{board.name}" created.', "success")
        if not template.getDefaultStages():
            flash("This board has no stages yet. Add the first stage to start placing tasks.", "info")
        return redirect(url_for("boards.show_board", board_id=board.board_id))

    return render_template("new_board.html", templates=templates, form=form, errors=errors)


# ---------- FR-04: edit, archive, restore, delete (Board Owner only) ----------

@boards_bp.route("/<int:board_id>/edit", methods=["POST"])
@board_role("owner")
def edit_board(board_id):
    board = _board_or_404(board_id)
    old_name, old_description = board.name, board.description
    try:
        with transaction():
            board.update(request.form.get("name"), request.form.get("description"))
            if board.name != old_name:
                ActivityLog.record(board_id, session["user_id"], "board_renamed",
                                   f'Renamed the board from "{old_name}" to "{board.name}"')
            if board.description != old_description:
                ActivityLog.record(board_id, session["user_id"], "board_description_changed",
                                   "Changed the board description")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("boards.board_settings", board_id=board_id))
    flash("Board saved.", "success")
    return redirect(url_for("boards.board_settings", board_id=board_id))


@boards_bp.route("/<int:board_id>/archive", methods=["POST"])
@board_role("owner")
def archive_board(board_id):
    """The board becomes read-only; nothing is deleted."""
    board = _board_or_404(board_id)
    if not board.is_archived:
        with transaction():
            board.archive()
            ActivityLog.record(board_id, session["user_id"], "board_archived", f'Archived the board "{board.name}"')
        flash("Board archived. It is now read-only.", "success")
    return redirect(url_for("boards.board_settings", board_id=board_id))


@boards_bp.route("/<int:board_id>/restore", methods=["POST"])
@board_role("owner")
def restore_board(board_id):
    board = _board_or_404(board_id)
    if board.is_archived:
        with transaction():
            board.restore()
            ActivityLog.record(board_id, session["user_id"], "board_restored", f'Restored the board "{board.name}"')
        flash("Board restored.", "success")
    return redirect(url_for("boards.board_settings", board_id=board_id))


@boards_bp.route("/<int:board_id>/delete", methods=["POST"])
@board_role("owner")
def delete_board(board_id):
    """Deletes the board for good. The Owner must type the board's name first
    (UC-06 step 6); the check is done here, on the server."""
    board = _board_or_404(board_id)
    if request.form.get("confirm_name", "").strip() != board.name:
        flash("The name you typed does not match. The board was not deleted.", "error")
        return redirect(url_for("boards.board_settings", board_id=board_id))
    name = board.name
    with transaction():
        board.delete()
    flash(f'Board "{name}" was deleted.', "success")
    return redirect(url_for("boards.list_boards"))


# ---------- FR-19: activity log ----------

@boards_bp.route("/<int:board_id>/activity")
@board_role()
def activity_log(board_id):
    """The board's history, newest first. Any member (Viewers too) may read it (UC-18).

    Filters come from the query string: ?user=<id>&action=<type>&limit=<n>.
    "Load more" is a link with a larger limit, so it works without JavaScript.
    """
    board = _board_or_404(board_id)
    membership = BoardMembership.find(board_id, session["user_id"])

    user_filter = request.args.get("user", type=int)
    action_filter = request.args.get("action") or None
    limit = request.args.get("limit", PAGE_SIZE, type=int)
    limit = max(PAGE_SIZE, min(limit, MAX_LIMIT))

    entries = ActivityLog.forBoard(board_id, user_filter, action_filter, limit)
    total = ActivityLog.countForBoard(board_id, user_filter, action_filter)
    return render_template(
        "activity_log.html", board=board, membership=membership, entries=entries,
        has_more=total > len(entries) and limit < MAX_LIMIT, next_limit=limit + PAGE_SIZE,
        people=ActivityLog.people(board_id), action_types=ActivityLog.actionTypes(board_id),
        user_filter=user_filter, action_filter=action_filter,
        filtered=user_filter is not None or action_filter is not None,
    )
