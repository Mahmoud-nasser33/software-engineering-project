"""dashboard blueprint: FR-20 dashboard, FR-19 activity log page.

The home route is a placeholder so the app runs before the real dashboard exists.
"""
from flask import Blueprint, render_template

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def home():
    # TODO (A, Phase 5): replace with the real dashboard (FR-20)
    return render_template("home.html")


# TODO (B): /boards/<board_id>/activity            -> FR-19
