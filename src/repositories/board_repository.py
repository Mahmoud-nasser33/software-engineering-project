"""BoardRepository: all SQL for the boards table (Bonus 1C).

Owner: Member B

The Board model (models/board.py) keeps the rules: the name check, an archived
board is read-only, what a duplicate copies (FR-23). This class only loads and
saves rows; create, edit, archive and delete use the generic insert / update /
delete of BaseRepository.
"""
from repositories.base import BaseRepository


class BoardRepository(BaseRepository):
    TABLE = "boards"
    ID = "board_id"
    MODEL = "models.board.Board"

    @classmethod
    def for_user(cls, user_id):
        """Returns: the user's boards, active ones first, A to Z, each with `role` and `task_count`."""
        return cls._all(
            "SELECT b.*, bm.role, "
            "  (SELECT COUNT(*) FROM tasks t JOIN stages s ON s.stage_id = t.stage_id "
            "   WHERE s.board_id = b.board_id) AS task_count "
            "FROM boards b JOIN board_memberships bm ON bm.board_id = b.board_id "
            "WHERE bm.user_id = ? ORDER BY b.is_archived, b.name COLLATE NOCASE",
            (user_id,),
        )
