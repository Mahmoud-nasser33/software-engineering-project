"""Board model (boards table). FR-04, FR-05.

Owner: Member B

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.
"""
from db import get_db
from models.base import Model
from models.board_membership import BoardMembership
from models.board_template import BoardTemplate
from models.stage import Stage

MAX_NAME_LENGTH = 60


class Board(Model):
    TABLE = "boards"
    ID = "board_id"

    # ---------- queries ----------

    @classmethod
    def forUser(cls, user_id):
        """Returns: list of the boards this user belongs to, active ones first.

        Every board also has `role` (the user's role on it) and `task_count`.
        """
        rows = get_db().execute(
            "SELECT b.*, bm.role, "
            "  (SELECT COUNT(*) FROM tasks t JOIN stages s ON s.stage_id = t.stage_id "
            "   WHERE s.board_id = b.board_id) AS task_count "
            "FROM boards b JOIN board_memberships bm ON bm.board_id = b.board_id "
            "WHERE bm.user_id = ? ORDER BY b.is_archived, b.name COLLATE NOCASE",
            (user_id,),
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    # ---------- FR-04 / FR-05: create ----------

    @classmethod
    def create(cls, name, description, template_id, owner):
        """Returns: new Board; `owner` is a User or a user id.

        In one go: the board row, the creator as its Board Owner, and one stage
        for every name in the template (Blank has none, FR-05). Raises
        ValueError when the name is empty or longer than 60 characters, or the
        template does not exist.
        """
        name = cls._clean_name(name)
        description = (description or "").strip() or None
        template = BoardTemplate.get(template_id) if template_id is not None else None
        if template is None:
            raise ValueError("Choose a template.")

        owner_id = getattr(owner, "user_id", owner)
        conn = get_db()
        board_id = conn.execute(
            "INSERT INTO boards (name, description, template_id) VALUES (?, ?, ?)",
            (name, description, template.template_id),
        ).lastrowid
        BoardMembership.add(board_id, owner_id, "owner")
        for stage_name in template.getDefaultStages():
            Stage.add(board_id, stage_name)
        return cls.get(board_id)

    # ---------- FR-04: edit, archive, restore, delete ----------

    def update(self, name, description):
        """Returns: None; raises ValueError for a bad name. An archived board is read-only."""
        self._check_not_archived()
        name = self._clean_name(name)
        description = (description or "").strip() or None
        get_db().execute(
            "UPDATE boards SET name = ?, description = ? WHERE board_id = ?",
            (name, description, self.board_id),
        )
        self.name, self.description = name, description

    def archive(self):
        """Returns: None; the board becomes read-only (nothing is deleted)."""
        get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (self.board_id,))
        self.is_archived = 1

    def restore(self):
        """Returns: None; an archived board can be changed again."""
        get_db().execute("UPDATE boards SET is_archived = 0 WHERE board_id = ?", (self.board_id,))
        self.is_archived = 0

    def delete(self):
        """Returns: None; removes the board with its stages, tasks and members (ON DELETE CASCADE).

        The controller checks that the user is the Board Owner and has confirmed.
        """
        get_db().execute("DELETE FROM boards WHERE board_id = ?", (self.board_id,))

    # ---------- helpers used by other members' code ----------

    def completionStage(self):
        """Returns: Stage with the highest position (the rightmost), or None if the board has no stages."""
        stages = Stage.forBoard(self.board_id)
        return stages[-1] if stages else None

    # ---------- validation ----------

    @staticmethod
    def _clean_name(name):
        name = (name or "").strip()
        if not name:
            raise ValueError("Board name is required.")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Board name can have at most {MAX_NAME_LENGTH} characters.")
        return name

    def _check_not_archived(self):
        if self.is_archived:
            raise ValueError("This board is archived and read-only. Restore it to change it.")
