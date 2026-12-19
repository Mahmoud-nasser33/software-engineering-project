"""boards blueprint package: boards, templates, invitations, members, duplicate, activity log.

Routes are in routes.py. The stage routes and the Board View are NOT here any more: they have their
own blueprint in controllers/stages (endpoint names start with "stages.").
"""
from controllers.boards.routes import boards_bp  # noqa: F401
