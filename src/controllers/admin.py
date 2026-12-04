"""admin blueprint: FR-21 admin account management (Phase 5).

Owner: Member A
"""
from flask import Blueprint

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# TODO (A, Phase 5): /users search, deactivate / reactivate, change system role -> FR-21
