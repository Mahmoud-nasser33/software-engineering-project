"""Access-control decorators used by every protected route.

Owner: jana
"""
from functools import wraps

from flask import abort, flash, redirect, request, session, url_for

from models.board_membership import BoardMembership
from models.user import User


def login_required(view):
    """Send guests to the Log in page."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    """Allow only an active user whose system role is Admin (FR-21).

    The role is read from the database on every request, not from the session,
    so an Admin who was demoted or deactivated loses access immediately.
    """
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        user = User.get(session["user_id"])
        if user is None or not user.is_active or user.system_role != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def board_role(*roles):
    """Allow only users whose role on this board is in `roles`.

    Use on routes that have a <int:board_id> part:
        @board_role("owner", "member")
    Pass no roles to allow any member of the board (owner, member or viewer).
    """
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            membership = BoardMembership.find(kwargs["board_id"], session["user_id"])
            if membership is None or (roles and membership.role not in roles):
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator
