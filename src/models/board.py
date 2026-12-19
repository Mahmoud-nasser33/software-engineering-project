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

    # ---------- FR-23: duplicate a board (bonus 2) ----------

    def duplicate(self, new_owner, include_tasks=False):
        """Returns: the new Board. `new_owner` is a User or a user id and becomes its Owner.

        Copies the stages (with WIP limits), the labels and the stale threshold; with
        include_tasks=True also the tasks with their checklists and labels. Assignees,
        comments, the activity log and members are NOT copied (the other members are not on
        the copy). The copy is never archived. Does not commit: call it inside
        db.transaction() so a failure halfway saves nothing (NFR-04).

        NOTE FOR MEMBERS C AND D: this copies rows of stages, labels, tasks, checklist_items and
        task_labels by column name. If you add a column to one of those tables, add it to the
        INSERT ... SELECT below, otherwise the copy loses it.
        """
        owner_id = getattr(new_owner, "user_id", new_owner)
        conn = get_db()
        name = f"Copy of {self.name}"[:MAX_NAME_LENGTH].strip()
        new_id = conn.execute(
            "INSERT INTO boards (name, description, template_id, stale_after_days) VALUES (?, ?, ?, ?)",
            (name, self.description, self.template_id, self.stale_after_days),
        ).lastrowid
        BoardMembership.add(new_id, owner_id, "owner")

        stage_map = {}
        old_stages = conn.execute("SELECT * FROM stages WHERE board_id = ? ORDER BY position", (self.board_id,))
        for old in old_stages.fetchall():
            stage_map[old["stage_id"]] = conn.execute(
                "INSERT INTO stages (board_id, name, position, wip_limit) VALUES (?, ?, ?, ?)",
                (new_id, old["name"], old["position"], old["wip_limit"]),
            ).lastrowid
        label_map = {}
        for old in conn.execute("SELECT * FROM labels WHERE board_id = ?", (self.board_id,)).fetchall():
            label_map[old["label_id"]] = conn.execute(
                "INSERT INTO labels (board_id, name, colour) VALUES (?, ?, ?)",
                (new_id, old["name"], old["colour"]),
            ).lastrowid

        if include_tasks:
            for old in conn.execute(
                "SELECT t.* FROM tasks t JOIN stages s ON s.stage_id = t.stage_id "
                "WHERE s.board_id = ? ORDER BY s.position, t.position", (self.board_id,),
            ).fetchall():
                task_id = conn.execute(
                    "INSERT INTO tasks (stage_id, created_by, title, description, priority, due_date, "
                    "position, is_blocked, blocked_reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (stage_map[old["stage_id"]], owner_id, old["title"], old["description"], old["priority"],
                     old["due_date"], old["position"], old["is_blocked"], old["blocked_reason"]),
                ).lastrowid
                for item in conn.execute(
                    "SELECT text, is_done, position FROM checklist_items WHERE task_id = ? ORDER BY position",
                    (old["task_id"],),
                ).fetchall():
                    conn.execute(
                        "INSERT INTO checklist_items (task_id, text, is_done, position) VALUES (?, ?, ?, ?)",
                        (task_id, item["text"], item["is_done"], item["position"]),
                    )
                for link in conn.execute(
                    "SELECT label_id FROM task_labels WHERE task_id = ?", (old["task_id"],)
                ).fetchall():
                    conn.execute("INSERT INTO task_labels (task_id, label_id) VALUES (?, ?)",
                                 (task_id, label_map[link["label_id"]]))
        return self.get(new_id)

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
