"""dashboard blueprint: FR-20 project dashboard.

Owner: jana

A guest sees a welcome page. A logged-in user sees the dashboard with the
task counters, the pending invitations and the recent mentions.

Data comes from the other members' methods (Phase 5 shared contracts):
  Invitation.pendingFor(user_id)            (Member B)
  Comment.recentMentionsFor(user_id, limit) (Member D)
  the filtered board URL                    (Member C)
"""
from flask import Blueprint, render_template, session

from models.board import Board
from models.dashboard_stats import DashboardStats
from models.invitation import Invitation

try:
    from models.comment import Comment
except ImportError:  # Member D's model is not merged yet
    Comment = None

dashboard_bp = Blueprint("dashboard", __name__)

MENTIONS_LIMIT = 5


def _recent_mentions(user_id):
    """Returns the user's recent mentions.

    Uses Member D's Comment.recentMentionsFor() once it exists on main;
    until then the dashboard simply shows no mentions.
    """
    finder = getattr(Comment, "recentMentionsFor", None)
    if finder is None:
        return []
    return finder(user_id, MENTIONS_LIMIT)


@dashboard_bp.route("/")
def home():
    if "user_id" not in session:
        return render_template("home.html")

    user_id = session["user_id"]
    boards = [board for board in Board.forUser(user_id) if not board.is_archived]

    stats = DashboardStats.forUser(user_id, boards)
    counters = {key: value["count"] for key, value in stats.items()}

    return render_template(
        "dashboard.html",
        boards=boards,
        counters=counters,
        stats=stats,
        invitations=Invitation.pendingFor(user_id),
        mentions=_recent_mentions(user_id),
    )
