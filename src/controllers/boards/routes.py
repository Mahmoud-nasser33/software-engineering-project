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
from models.invitation import INVITABLE_ROLES, Invitation
from models.notification import Notification
from models.user import User

boards_bp = Blueprint("boards", __name__, url_prefix="/boards")

# NOTE FOR OTHER MEMBERS (added by Member B in Phase 5, FR-06 / FR-07):
# - New routes in this file: /boards/invitations (+ accept / decline), /<id>/invitations,
#   /<id>/members, /<id>/members/<user_id>/role|remove, /<id>/transfer, /<id>/leave.
#   Do not reuse these paths. If you add a route with another <int:board_id> path, keep it
#   different from these.
# - The stage routes and the Board View live in controllers/stages (their own "stages" blueprint
#   since bonus 1A). Use url_for("stages.show_board") and url_for("stages.board_settings"), not
#   the "boards." names. See controllers/stages/__init__.py for the full rename list.
# - Leaving or removing a member unassigns their tasks inside BoardMembership (models/board_membership.py).
#   Member D: when Task.unassignMember() exists, call it from there (see the NOTE in that file).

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
        return redirect(url_for("stages.show_board", board_id=board.board_id))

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
        return redirect(url_for("stages.board_settings", board_id=board_id))
    flash("Board saved.", "success")
    return redirect(url_for("stages.board_settings", board_id=board_id))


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
    return redirect(url_for("stages.board_settings", board_id=board_id))


@boards_bp.route("/<int:board_id>/restore", methods=["POST"])
@board_role("owner")
def restore_board(board_id):
    board = _board_or_404(board_id)
    if board.is_archived:
        with transaction():
            board.restore()
            ActivityLog.record(board_id, session["user_id"], "board_restored", f'Restored the board "{board.name}"')
        flash("Board restored.", "success")
    return redirect(url_for("stages.board_settings", board_id=board_id))


@boards_bp.route("/<int:board_id>/delete", methods=["POST"])
@board_role("owner")
def delete_board(board_id):
    """Deletes the board for good. The Owner must type the board's name first
    (UC-06 step 6); the check is done here, on the server."""
    board = _board_or_404(board_id)
    if request.form.get("confirm_name", "").strip() != board.name:
        flash("The name you typed does not match. The board was not deleted.", "error")
        return redirect(url_for("stages.board_settings", board_id=board_id))
    name = board.name
    with transaction():
        board.delete()
    flash(f'Board "{name}" was deleted.', "success")
    return redirect(url_for("boards.list_boards"))


# ---------- FR-23: duplicate a board (bonus 2) ----------

@boards_bp.route("/<int:board_id>/duplicate", methods=["POST"])
@board_role()
def duplicate_board(board_id):
    """Any member may copy a board; the person who copies becomes the Owner of the copy."""
    board = _board_or_404(board_id)
    include_tasks = request.form.get("include_tasks") == "1"
    with transaction():
        copy = board.duplicate(session["user_id"], include_tasks=include_tasks)
        ActivityLog.record(copy.board_id, session["user_id"], "board_created",
                           f'Duplicated the board "{board.name}"' + (" with its tasks" if include_tasks else ""))
    flash(f'Board duplicated as "{copy.name}". You are its Owner.', "success")
    return redirect(url_for("stages.show_board", board_id=copy.board_id))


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


# ---------- FR-06: invitations ----------

@boards_bp.route("/invitations")
@login_required
def my_invitations():
    """The invitations waiting for an answer from the logged-in user (UC: accept or decline)."""
    return render_template("invitations.html", invitations=Invitation.pendingFor(session["user_id"]))


@boards_bp.route("/invitations/<int:invitation_id>/accept", methods=["POST"])
@login_required
def accept_invitation(invitation_id):
    invitation = _own_invitation_or_404(invitation_id)
    try:
        with transaction():
            invitation.accept()
            ActivityLog.record(invitation.board_id, session["user_id"], "member_joined",
                               f"Joined the board as {_role_label(invitation.role)}")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("boards.my_invitations"))
    flash("You joined the board.", "success")
    return redirect(url_for("stages.show_board", board_id=invitation.board_id))


@boards_bp.route("/invitations/<int:invitation_id>/decline", methods=["POST"])
@login_required
def decline_invitation(invitation_id):
    invitation = _own_invitation_or_404(invitation_id)
    try:
        with transaction():
            invitation.decline()
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("Invitation declined.", "success")
    return redirect(url_for("boards.my_invitations"))


@boards_bp.route("/<int:board_id>/invitations", methods=["POST"])
@board_role("owner")
def invite_member(board_id):
    """The Board Owner invites an existing user by email (unknown email or a current member is an error)."""
    board = _board_or_404(board_id)
    if board.is_archived:
        return _archived_members_redirect(board_id)
    try:
        with transaction():
            invitation = Invitation.create(
                board_id, session["user_id"], request.form.get("email"), request.form.get("role"))
            ActivityLog.record(board_id, session["user_id"], "member_invited",
                               f"Invited {request.form.get('email', '').strip()} as {_role_label(invitation.role)}")
            Notification.invited(invitation, board.name)   # FR-22
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("Invitation sent. It expires in 7 days.", "success")
    return redirect(url_for("boards.members", board_id=board_id))


@boards_bp.route("/<int:board_id>/invitations/<int:invitation_id>/cancel", methods=["POST"])
@board_role("owner")
def cancel_invitation(board_id, invitation_id):
    invitation = Invitation.get(invitation_id)
    if invitation is None or invitation.board_id != board_id:
        abort(404)
    try:
        with transaction():
            invitation.cancel()
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("Invitation cancelled.", "success")
    return redirect(url_for("boards.members", board_id=board_id))


# ---------- FR-07: team members ----------

@boards_bp.route("/<int:board_id>/members")
@board_role()
def members(board_id):
    """Everyone on the board. The Owner also sees the controls and the open invitations."""
    board = _board_or_404(board_id)
    membership = BoardMembership.find(board_id, session["user_id"])
    return render_template(
        "members.html", board=board, membership=membership,
        members=BoardMembership.members(board_id),
        invitations=Invitation.pendingForBoard(board_id) if membership.isOwner() else [],
        invitable_roles=INVITABLE_ROLES,
    )


@boards_bp.route("/<int:board_id>/members/<int:user_id>/role", methods=["POST"])
@board_role("owner")
def change_member_role(board_id, user_id):
    board = _board_or_404(board_id)
    if board.is_archived:
        return _archived_members_redirect(board_id)
    target = _member_or_404(board_id, user_id)
    try:
        with transaction():
            unassigned = target.changeRole(request.form.get("role"))
            ActivityLog.record(board_id, session["user_id"], "member_role_changed",
                               f"Changed the role of {_name_of(user_id)} to {_role_label(target.role)}")
    except ValueError as error:
        flash(str(error), "error")
    else:
        note = f" {unassigned} task(s) were unassigned." if unassigned else ""
        flash(f"Role saved.{note}", "success")
    return redirect(url_for("boards.members", board_id=board_id))


@boards_bp.route("/<int:board_id>/members/<int:user_id>/remove", methods=["POST"])
@board_role("owner")
def remove_member(board_id, user_id):
    board = _board_or_404(board_id)
    if board.is_archived:
        return _archived_members_redirect(board_id)
    target = _member_or_404(board_id, user_id)
    name = _name_of(user_id)
    try:
        with transaction():
            unassigned = target.remove()
            ActivityLog.record(board_id, session["user_id"], "member_removed",
                               f"Removed {name} from the board")
    except ValueError as error:
        flash(str(error), "error")
    else:
        note = f" {unassigned} task(s) were unassigned." if unassigned else ""
        flash(f"{name} was removed from the board.{note}", "success")
    return redirect(url_for("boards.members", board_id=board_id))


@boards_bp.route("/<int:board_id>/transfer", methods=["POST"])
@board_role("owner")
def transfer_ownership(board_id):
    board = _board_or_404(board_id)
    if board.is_archived:
        return _archived_members_redirect(board_id)
    new_owner_id = _int_or_none(request.form.get("new_owner_id"))
    owner = BoardMembership.find(board_id, session["user_id"])
    try:
        if new_owner_id is None:
            raise ValueError("Choose the member who becomes the new owner.")
        with transaction():
            owner.transferOwnership(new_owner_id)
            ActivityLog.record(board_id, session["user_id"], "ownership_transferred",
                               f"Transferred ownership of the board to {_name_of(new_owner_id)}")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("boards.members", board_id=board_id))
    flash("Ownership transferred. You are now a Team Member of this board.", "success")
    return redirect(url_for("boards.members", board_id=board_id))


@boards_bp.route("/<int:board_id>/leave", methods=["POST"])
@board_role()
def leave_board(board_id):
    """Any member may leave; the Owner must transfer ownership first. Their tasks become unassigned."""
    board = _board_or_404(board_id)
    membership = BoardMembership.find(board_id, session["user_id"])
    name = _name_of(session["user_id"])
    try:
        with transaction():
            membership.leave()
            ActivityLog.record(board_id, session["user_id"], "member_left", f"{name} left the board")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("boards.members", board_id=board_id))
    flash(f'You left "{board.name}".', "success")
    return redirect(url_for("boards.list_boards"))


# ---------- helpers for FR-06 / FR-07 ----------

def _own_invitation_or_404(invitation_id):
    """An invitation can only be answered by the person it was sent to."""
    invitation = Invitation.get(invitation_id)
    if invitation is None:
        abort(404)
    if invitation.invitee_id != session["user_id"]:
        abort(403)
    return invitation


def _member_or_404(board_id, user_id):
    membership = BoardMembership.find(board_id, user_id)
    if membership is None:
        abort(404)
    return membership


def _name_of(user_id):
    user = User.get(user_id)
    return user.name if user else "a user"


def _role_label(role):
    return {"owner": "Board Owner", "member": "Team Member", "viewer": "Viewer"}.get(role, role)


def _archived_members_redirect(board_id):
    flash("This board is archived and read-only. Restore it to change its members.", "error")
    return redirect(url_for("boards.members", board_id=board_id))
