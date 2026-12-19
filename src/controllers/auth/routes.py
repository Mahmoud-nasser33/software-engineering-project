"""auth blueprint: FR-01 register / log in / log out, FR-02 password reset, FR-03 profile.

Owner: jana
"""
import os

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)

from db import transaction
from decorators import login_required
from models.password_reset_token import PasswordResetToken
from models.user import User

auth_bp = Blueprint("auth", __name__)

ALLOWED_AVATAR_TYPES = {"png", "jpg", "jpeg"}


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
                with transaction():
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


# ---------- FR-02: simulated password reset ----------

@auth_bp.route("/reset", methods=["GET", "POST"])
def reset_request():
    """Step 1: ask for the email. No email server exists, so the link is shown here."""
    submitted, reset_link, email = False, None, ""
    if request.method == "POST":
        submitted = True
        email = request.form.get("email", "").strip()
        user = User.findByEmail(email)
        # an unknown email gets the same neutral message and no token
        if user and user.is_active:
            with transaction():
                token = PasswordResetToken.create(user)
            reset_link = url_for("auth.reset_password", token=token.token)
    return render_template("reset_request.html", submitted=submitted,
                           reset_link=reset_link, email=email,
                           minutes=current_app.config["RESET_TOKEN_MINUTES"])


@auth_bp.route("/reset/<token>", methods=["GET", "POST"])
def reset_password(token):
    """Step 2: choose a new password with the one-time link."""
    record = PasswordResetToken.get(token)
    user = User.get(record.user_id) if record else None
    if record is None or not record.isValid() or user is None or not user.is_active:
        return render_template("reset_password.html", invalid=True, errors={}), 400

    errors = {}
    if request.method == "POST":
        new = request.form.get("new_password", "")
        if new != request.form.get("confirm", ""):
            errors["confirm"] = "Passwords do not match."
        else:
            try:
                with transaction():   # the new password and the used token are saved together
                    user.resetPassword(new)
                    record.markUsed()
            except ValueError as error:
                errors["new_password"] = str(error)
            else:
                flash("Your password was changed. Please log in.", "success")
                return redirect(url_for("auth.login"))
    return render_template("reset_password.html", invalid=False, errors=errors)


# ---------- FR-03: profile ----------

def _save_avatar(user, file):
    """Save the uploaded picture and return its file name (raises ValueError)."""
    name = file.filename or ""
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in ALLOWED_AVATAR_TYPES:
        raise ValueError("The picture must be a PNG or JPG file.")
    folder = current_app.config["AVATAR_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    filename = f"user_{user.user_id}.{extension}"
    file.save(os.path.join(folder, filename))
    return filename


def _remove_old_avatar(old_name, new_name):
    if old_name and old_name != new_name:
        path = os.path.join(current_app.config["AVATAR_FOLDER"], old_name)
        if os.path.exists(path):
            os.remove(path)


@auth_bp.errorhandler(413)
def picture_too_large(_error):
    flash("The picture is too large. The limit is 2 MB.", "error")
    return redirect(url_for("auth.profile"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = User.get(session["user_id"])
    if user is None or not user.is_active:
        session.clear()
        return redirect(url_for("auth.login"))

    errors = {}
    if request.method == "POST":
        which = request.form.get("form")

        if which == "details":
            name = request.form.get("name", "").strip()
            file = request.files.get("avatar")
            avatar = None
            if not name:
                errors["name"] = "Name is required."
            elif file and file.filename:
                try:
                    avatar = _save_avatar(user, file)
                except ValueError as error:
                    errors["avatar"] = str(error)
            if not errors:
                old_avatar = user.avatar
                with transaction():
                    user.updateProfile(name, avatar)
                if avatar:
                    _remove_old_avatar(old_avatar, avatar)
                session["user_name"] = user.name
                flash("Profile updated.", "success")
                return redirect(url_for("auth.profile"))

        elif which == "password":
            new = request.form.get("new_password", "")
            if new != request.form.get("confirm", ""):
                errors["confirm"] = "Passwords do not match."
            else:
                try:
                    with transaction():
                        user.changePassword(request.form.get("current_password", ""), new)
                except ValueError as error:
                    field = "current_password" if "current" in str(error).lower() else "new_password"
                    errors[field] = str(error)
                else:
                    flash("Password changed.", "success")
                    return redirect(url_for("auth.profile"))

    return render_template("profile.html", user=user, errors=errors)
