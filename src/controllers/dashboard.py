"""dashboard blueprint: FR-20 project dashboard.

Owner: jana

A guest sees a welcome page. A logged-in user sees the dashboard. For now the
counters, invitations and mentions are fixed placeholders (see the Phase 5
shared contracts); they are replaced with real data when the other members'
methods are ready:
  Invitation.pendingFor(user_id)            (Member B)
  Comment.recentMentionsFor(user_id, limit) (Member D)
  the filtered board URL                    (Member C)
"""
from flask import Blueprint, render_template, session

from models.board import Board

dashboard_bp = Blueprint("dashboard", __name__)


def _counters(user_id):
    """Returns: the five task counters. TODO (jana): real queries, once FR-18 filters exist."""
    return {"assigned": 0, "overdue": 0, "due_soon": 0, "blocked": 0, "stale": 0}


@dashboard_bp.route("/")
def home():
    if "user_id" not in session:
        return render_template("home.html")

    user_id = session["user_id"]
    boards = [board for board in Board.forUser(user_id) if not board.is_archived]
    return render_template(
        "dashboard.html",
        boards=boards,
        counters=_counters(user_id),
        invitations=[],      # TODO (jana): Invitation.pendingFor(user_id)
        mentions=[],         # TODO (jana): Comment.recentMentionsFor(user_id, 5)
    )