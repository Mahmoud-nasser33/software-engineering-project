"""Label management in Board Settings (FR-17, UC-13).

Owner: Member D. The routes belong to the stages blueprint, next to Board Settings (bonus 1A).
Only the Board Owner may manage a board's labels (the settings page is owner-only).
"""
from flask import abort, flash, redirect, request, session, url_for

from controllers.stages.routes import stages_bp
from db import transaction
from decorators import board_role
from models.activity_log import ActivityLog
from models.board import Board
from models.label import Label


def _writable_board(board_id):
    """The board, or None (after a flash) when it is archived and read-only."""
    board = Board.get(board_id)
    if board is None:
        abort(404)
    if board.is_archived:
        flash("This board is archived and read-only.", "error")
        return None
    return board


def _label_on_board(label_id, board_id):
    label = Label.get(label_id)
    if label is None or label.board_id != board_id:
        abort(404)
    return label


def _back(board_id):
    return redirect(url_for("stages.board_settings", board_id=board_id) + "#labels")


@stages_bp.route("/<int:board_id>/labels", methods=["POST"])
@board_role("owner")
def create_board_label(board_id):
    """Create a label. A name that already exists (any letter case) reuses the old label."""
    if _writable_board(board_id) is None:
        return _back(board_id)
    name, colour = request.form.get("name"), request.form.get("colour")
    try:
        existing = Label.findByName(board_id, name)
        with transaction():
            label = Label.create(board_id, name, colour)
            if existing is None:
                ActivityLog.record(board_id, session["user_id"], "label_created",
                                   f'Created the label "{label.name}"')
    except ValueError as error:
        flash(str(error), "error")
        return _back(board_id)
    if existing is None:
        flash(f'Label "{label.name}" created.', "success")
    else:
        flash(f'The label "{label.name}" already exists, so it was not added again.', "info")
    return _back(board_id)


@stages_bp.route("/<int:board_id>/labels/<int:label_id>/update", methods=["POST"])
@board_role("owner")
def update_board_label(board_id, label_id):
    """Rename and/or recolour a label."""
    if _writable_board(board_id) is None:
        return _back(board_id)
    label = _label_on_board(label_id, board_id)
    old_name = label.name
    try:
        with transaction():
            new_name = (request.form.get("name") or "").strip()
            if new_name != label.name:
                label.rename(new_name)
            label.recolour(request.form.get("colour"))
            ActivityLog.record(board_id, session["user_id"], "label_updated",
                               f'Changed the label "{old_name}"')
    except ValueError as error:
        flash(str(error), "error")
        return _back(board_id)
    flash(f'Label "{label.name}" saved.', "success")
    return _back(board_id)


@stages_bp.route("/<int:board_id>/labels/<int:label_id>/delete", methods=["POST"])
@board_role("owner")
def delete_board_label(board_id, label_id):
    """Delete a label. It also leaves every task that carried it; the tasks stay."""
    if _writable_board(board_id) is None:
        return _back(board_id)
    label = _label_on_board(label_id, board_id)
    name = label.name
    with transaction():
        label.delete()
        ActivityLog.record(board_id, session["user_id"], "label_deleted", f'Deleted the label "{name}"')
    flash(f'Label "{name}" deleted.', "success")
    return _back(board_id)
