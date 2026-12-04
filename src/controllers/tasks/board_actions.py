"""Board actions on tasks.

Owners: Member B (FR-10 create), Member C (FR-13 move, using the FR-09 WIP check)
"""
from controllers.tasks import tasks_bp  # noqa: F401

# TODO (B): POST /tasks  (stage_id, title, description, priority)    -> FR-10
# TODO (C): POST /tasks/<task_id>/move  JSON {stage_id, position}    -> FR-13
#           check Stage.isFull() inside db.transaction(immediate=True) -> FR-09
