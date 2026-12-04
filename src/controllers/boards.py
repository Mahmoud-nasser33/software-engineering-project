"""boards blueprint: boards, templates, invitations, members, stages and WIP limits.

Owners: Member B (FR-04, FR-05, FR-06, FR-07), Member C (FR-08, FR-09)
"""
from flask import Blueprint

boards_bp = Blueprint("boards", __name__, url_prefix="/boards")

# TODO (B): /new, /<board_id>, /<board_id>/edit, /archive, /delete   -> FR-04, FR-05
# TODO (B, Phase 5): /<board_id>/members, invitations                -> FR-06, FR-07
# TODO (C): /<board_id>/settings stages: add, rename, reorder, delete -> FR-08
# TODO (C): stage WIP limit, stale threshold                         -> FR-09, FR-14
