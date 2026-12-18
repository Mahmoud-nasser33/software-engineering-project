"""tasks blueprint, split in two files so two members can work without conflicts:

- board_actions.py: create and move tasks on the board (FR-10, FR-13)
- details.py:       the task panel: edit, block, delete, assign, due dates (FR-11, FR-12, FR-14)
- dependencies.py:  "waits for" links between tasks (FR-25, bonus)
"""
from flask import Blueprint

tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")

# The route modules attach their routes to tasks_bp when imported.
from controllers.tasks import board_actions, dependencies, details  # noqa: E402,F401
