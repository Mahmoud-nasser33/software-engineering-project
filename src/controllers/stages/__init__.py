"""stages blueprint package (FR-08 stages, FR-09 WIP limits, FR-13 Board View).

NOTE FOR EVERY MEMBER (bonus 1A, Member B): these routes used to be attached to the boards
blueprint by an import side effect. They now have a blueprint of their own, with the same URLs
(/boards/<id>, /boards/<id>/settings, /boards/<id>/stages/...), but the endpoint names changed:

    boards.show_board     -> stages.show_board
    boards.board_settings -> stages.board_settings
    boards.add_stage      -> stages.add_stage
    boards.update_stage   -> stages.update_stage
    boards.reorder_stage  -> stages.reorder_stage
    boards.delete_stage   -> stages.delete_stage
    boards.create_board_label / update_board_label / delete_board_label -> stages.(same name)
    boards.save_view / apply_saved_view / rename_saved_view / delete_saved_view -> stages.(same name)

Member D's label_settings.py and saved_views.py moved into this package (labels.py and
saved_views.py) because they belong to Board Settings and the Board View. Their code is unchanged
apart from the blueprint they attach to.

Use the new names in url_for() (templates and controllers). Old names raise BuildError.
"""
from controllers.stages.routes import stages_bp  # noqa: F401

# The other route modules attach their routes to stages_bp when imported (like controllers/tasks).
from controllers.stages import labels, saved_views  # noqa: E402,F401
