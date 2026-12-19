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
from models.dashboard_stats import DashboardStats

dashboard_bp = Blueprint("dashboard", __name__)


def _counters(user_id, boards):
    """Returns the real task counters for the dashboard."""
    stats = DashboardStats.forUser(user_id, boards)
    return {
        key: value["count"]
        for key, value in stats.items()
    }

@dashboard_bp.route("/")
def home():
    if "user_id" not in session:
        return render_template("home.html")

    user_id = session["user_id"]
    boards = [board for board in Board.forUser(user_id) if not board.is_archived]
    return render_template(
        "dashboard.html",
        boards=boards,
        counters=_counters(user_id, boards),
        invitations=[],      # TODO (jana): Invitation.pendingFor(user_id)
        mentions=[],         # TODO (jana): Comment.recentMentionsFor(user_id, 5)
    )