"""help blueprint: the FAQ page promised in the SRS (User Interface and user documentation).

Owner: Member C

The page is static text, so anyone can open it, logged in or not.
"""
from flask import Blueprint, render_template

help_bp = Blueprint("help", __name__)


@help_bp.route("/faq")
def faq():
    """Short answers to common questions, e.g. why a task cannot enter a full stage."""
    return render_template("faq.html")
