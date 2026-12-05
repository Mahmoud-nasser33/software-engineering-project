"""auth blueprint: FR-01 register / log in / log out, FR-02 password reset, FR-03 profile.

Owner: jana
"""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models.user import User

auth_bp = Blueprint("auth", __name__)


def _start_session(user):
    """Log the user in. The 30-minute idle limit is set in config.py and app.py."""
    session.clear()
    session["user_id"] = user.user_id
    session["user_name"] = user.name
    session["system_role"] = user.system_role


def _safe_next(target):
    """Only follow a 'next' address that stays inside this site."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("dashboard.home")


def _field_for(message):
    """Decide which form field a User.register() error belongs to."""
    text = message.lower()
    if "name" in text:
        return "name"
    if "email" in text:
        return "email"
    return "password"


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard.home"))

    errors, form = {}, {}
    if request.method == "POST":
        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
        }
        password = request.form.get("password", "")
        if password != request.form.get("confirm", ""):
            errors["confirm"] = "Passwords do not match."
        else:
            try:
                user = User.register(form["name"], form["email"], password)
            except ValueError as error:
                errors[_field_for(str(error))] = str(error)
            else:
                _start_session(user)
                flash("Welcome to Team Kanban!", "success")
                return redirect(url_for("dashboard.home"))
    return render_template("register.html", errors=errors, form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard.home"))

    error, email = None, ""
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        user = User.findByEmail(email)
        if user and user.is_active and user.checkPassword(request.form.get("password", "")):
            _start_session(user)
            return redirect(_safe_next(request.args.get("next")))
        # the same message for an unknown email, a wrong password and a
        # deactivated account, so the page never reveals which one it was
        error = "Invalid email or password."
    return render_template("login.html", error=error, email=email)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


# TODO (jana): /reset, /reset/<token>                 -> FR-02
# TODO (jana): /profile                               -> FR-03
