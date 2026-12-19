"""Saved views of the Board View (bonus FR-24). Owner: Member D.

Save the current FR-18 filter/sort under a name, reapply it in one click,
rename it, delete it. Views are private to the user who made them.
"""
from flask import abort, flash, redirect, request, session, url_for

from controllers.boards import boards_bp
from controllers.stages import _load_board, _login_redirect
from db import transaction
from models.saved_view import SavedView


def _board_url(board_id, query_string=""):
    url = url_for("boards.show_board", board_id=board_id)
    return f"{url}?{query_string}" if query_string else url


def _guard(board_id):
    """Returns: the user id, or None when the visitor must log in. Non-members are refused by _load_board."""
    if "user_id" not in session:
        return None
    _load_board(board_id, owner_only=False)
    return session["user_id"]


@boards_bp.route("/<int:board_id>/views", methods=["POST"])
def save_view(board_id):
    """Save the filter currently shown on the board under a name."""
    user_id = _guard(board_id)
    if user_id is None:
        return _login_redirect()
    query_string = SavedView.cleanQuery(request.form.get("query_string"))
    try:
        with transaction(immediate=True):
            SavedView.create(user_id, board_id, request.form.get("name"), query_string)
        flash("View saved.", "success")
    except ValueError as rejected:
        flash(str(rejected), "error")
    return redirect(_board_url(board_id, query_string))


@boards_bp.route("/<int:board_id>/views/<int:view_id>/apply", methods=["GET"])
def apply_saved_view(board_id, view_id):
    """One click: redirect to the board with the saved filter."""
    user_id = _guard(board_id)
    if user_id is None:
        return _login_redirect()
    view = SavedView.find(view_id, user_id, board_id)
    if view is None:
        abort(404)
    return redirect(_board_url(board_id, view["query_string"]))


@boards_bp.route("/<int:board_id>/views/<int:view_id>/rename", methods=["POST"])
def rename_saved_view(board_id, view_id):
    user_id = _guard(board_id)
    if user_id is None:
        return _login_redirect()
    try:
        with transaction(immediate=True):
            found = SavedView.rename(view_id, user_id, board_id, request.form.get("name"))
    except ValueError as rejected:
        flash(str(rejected), "error")
        return redirect(_board_url(board_id))
    if not found:
        abort(404)
    flash("View renamed.", "success")
    return redirect(_board_url(board_id))


@boards_bp.route("/<int:board_id>/views/<int:view_id>/delete", methods=["POST"])
def delete_saved_view(board_id, view_id):
    user_id = _guard(board_id)
    if user_id is None:
        return _login_redirect()
    with transaction(immediate=True):
        found = SavedView.delete(view_id, user_id, board_id)
    if not found:
        abort(404)
    flash("View deleted.", "success")
    return redirect(_board_url(board_id))
