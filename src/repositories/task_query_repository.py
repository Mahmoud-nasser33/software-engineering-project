"""TaskQueryRepository: the read queries behind the Board View search (FR-18, Bonus 1C).

Owner: Member C

TaskSearch (models/task_search.py) decides WHAT to show from the URL and
hands this class a list of filter strategies and one sort strategy
(repositories/task_filters.py, Bonus 1D). This class joins them into one
parameterised SELECT per stage, without knowing which strategies it got.
"""
from repositories.base import BaseRepository
from repositories.task_filters import SORTS, DEFAULT_SORT


class TaskQueryRepository(BaseRepository):
    TABLE = "tasks"
    ID = "task_id"
    MODEL = "models.task.Task"

    @classmethod
    def search_stage(cls, stage_id, filters=(), sort=None, context=None):
        """Returns: the stage's tasks that meet every filter, in the order of the sort strategy.

        filters: TaskFilter objects (all must match); sort: a TaskSort (default: board order);
        context: the FilterContext the time-based filters need.
        """
        sql = ["SELECT t.* FROM tasks t WHERE t.stage_id = ?"]
        params = [stage_id]
        for task_filter in filters:
            condition, values = task_filter.condition(context)
            sql.append(f"AND {condition}")
            params.extend(values)
        sql.append("ORDER BY " + (sort or SORTS[DEFAULT_SORT]).order_by())
        return cls._all(" ".join(sql), params)

    @classmethod
    def assignee_choices(cls, board_id):
        """Returns: list of {user_id, name}: the board's Owner and Team Members (who can be assigned)."""
        rows = cls._db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm JOIN users u ON u.user_id = bm.user_id "
            "WHERE bm.board_id = ? AND bm.role IN ('owner', 'member') ORDER BY u.name",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def label_choices(cls, board_id):
        """Returns: list of {label_id, name, colour} for the board (labels come from FR-17)."""
        rows = cls._db().execute(
            "SELECT label_id, name, colour FROM labels WHERE board_id = ? ORDER BY name COLLATE NOCASE",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]
