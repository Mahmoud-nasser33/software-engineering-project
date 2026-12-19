"""Board model (boards table). FR-04, FR-05.

Owner: Member B

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.

All SQL lives in BoardRepository (Bonus 1C); this class keeps the rules.
"""
from models.base import Model
from models.board_membership import BoardMembership
from models.board_template import BoardTemplate
from models.stage import Stage
from repositories.board_repository import BoardRepository
from repositories.checklist_repository import ChecklistRepository
from repositories.label_repository import LabelRepository
from repositories.stage_repository import StageRepository
from repositories.task_repository import TaskRepository

MAX_NAME_LENGTH = 60


class Board(Model):
    TABLE = "boards"
    ID = "board_id"
    REPOSITORY = BoardRepository

    # ---------- queries ----------

    @classmethod
    def forUser(cls, user_id):
        """Returns: list of the boards this user belongs to, active ones first.

        Every board also has `role` (the user's role on it) and `task_count`.
        """
        return BoardRepository.for_user(user_id)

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
        board_id = BoardRepository.insert(name=name, description=description, template_id=template.template_id)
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
        BoardRepository.update(self.board_id, name=name, description=description)
        self.name, self.description = name, description

    def archive(self):
        """Returns: None; the board becomes read-only (nothing is deleted)."""
        BoardRepository.update(self.board_id, is_archived=1)
        self.is_archived = 1

    def restore(self):
        """Returns: None; an archived board can be changed again."""
        BoardRepository.update(self.board_id, is_archived=0)
        self.is_archived = 0

    def delete(self):
        """Returns: None; removes the board with its stages, tasks and members (ON DELETE CASCADE).

        The controller checks that the user is the Board Owner and has confirmed.
        """
        BoardRepository.delete(self.board_id)

    # ---------- FR-23: duplicate a board (bonus 2) ----------

    def duplicate(self, new_owner, include_tasks=False):
        """Returns: the new Board. `new_owner` is a User or a user id and becomes its Owner.

        Copies the stages (with WIP limits), the labels and the stale threshold; with
        include_tasks=True also the tasks with their checklists and labels. Assignees,
        comments, dependencies, the activity log and members are NOT copied (the other members
        are not on the copy). The copy is never archived. Does not commit: call it inside
        db.transaction() so a failure halfway saves nothing (NFR-04).

        NOTE FOR MEMBERS C AND D: this copies stages, labels, tasks, checklist_items and
        task_labels field by field through your repositories. If you add a column to one of
        those tables, add it to the matching insert(...) below, otherwise the copy loses it.
        """
        owner_id = getattr(new_owner, "user_id", new_owner)
        name = f"Copy of {self.name}"[:MAX_NAME_LENGTH].strip()
        new_id = BoardRepository.insert(name=name, description=self.description,
                                        template_id=self.template_id, stale_after_days=self.stale_after_days)
        BoardMembership.add(new_id, owner_id, "owner")

        old_stages = StageRepository.for_board(self.board_id)
        stage_map = {
            s.stage_id: StageRepository.insert(board_id=new_id, name=s.name, position=s.position,
                                               wip_limit=s.wip_limit)
            for s in old_stages
        }
        label_map = {
            label.label_id: LabelRepository.insert(board_id=new_id, name=label.name, colour=label.colour)
            for label in LabelRepository.for_board(self.board_id)
        }

        if include_tasks:
            old_tasks = [t for s in old_stages for t in TaskRepository.for_stage(s.stage_id)]
            labels_of = LabelRepository.for_tasks(t.task_id for t in old_tasks)
            for old in old_tasks:
                task_id = TaskRepository.insert(
                    stage_id=stage_map[old.stage_id], created_by=owner_id, title=old.title,
                    description=old.description, priority=old.priority, due_date=old.due_date,
                    position=old.position, is_blocked=old.is_blocked, blocked_reason=old.blocked_reason,
                )
                for item in ChecklistRepository.for_task(old.task_id):
                    ChecklistRepository.insert(task_id=task_id, text=item.text, is_done=item.is_done,
                                               position=item.position)
                for link in labels_of.get(old.task_id, []):
                    LabelRepository.attach(task_id, label_map[link["label_id"]])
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
