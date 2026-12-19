"""admin blueprint: FR-21 admin account management.

Owner: jana

Every route needs the Admin system role (admin_required). Nobody is an Admin
after a fresh install, so the first one is made on the command line:
    flask --app app admin make-admin <email>      (run inside the src folder)
"""
import click
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from db import transaction
from decorators import admin_required
from models.user import ROLES, User

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _user_or_404(user_id):
    user = User.get(user_id)
    if user is None:
        abort(404)
    return user


@admin_bp.route("/users")
@admin_required
def users():
    """Search all accounts; filters come from the query string (?q=&status=&role=)."""
    text = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    role = request.args.get("role", "")
    return render_template(
        "admin_users.html", people=User.search(text, status, role),
        q=text, status=status, role=role, roles=ROLES, me=session["user_id"],
    )


@admin_bp.route("/users/<int:user_id>/active", methods=["POST"])
@admin_required
def set_active(user_id):
    """Deactivate (active=0) or reactivate (active=1) an account."""
    user = _user_or_404(user_id)
    activate = request.form.get("active") == "1"
    if user.user_id == session["user_id"] and not activate:
        flash("You cannot deactivate your own account.", "error")
    else:
        try:
            # immediate: two Admins cannot both pass the "last active Admin" check at once
            with transaction(immediate=True):
                user.setActive(activate)
        except ValueError as error:
            flash(str(error), "error")
        else:
            flash(f"{user.name} was {'reactivated' if activate else 'deactivated'}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def set_role(user_id):
    """Change an account's system role between User and Admin."""
    user = _user_or_404(user_id)
    role = request.form.get("role", "")
    try:
        with transaction(immediate=True):
            user.setRole(role)
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash(f"{user.name} is now {role}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.cli.command("make-admin")
@click.argument("email")
def make_admin(email):
    """Give the Admin role to an existing account."""
    user = User.findByEmail(email)
    if user is None:
        raise click.ClickException("There is no account with that email.")
    with transaction():
        user.setRole("admin")
    click.echo(f"{user.name} is now an Admin.")
