"""TaskQueryRepository: the read queries behind the Board View search (FR-18, Bonus 1C).

Owner: Member C

TaskSearch (models/task_search.py) decides WHAT to show from the URL; this
class turns those choices into one parameterised SELECT per stage. Every
value is passed as a ? parameter, never written into the SQL text.
"""
from repositories.base import BaseRepository


def _escape_like(text):
    """Make %, _ and \\ in the user's keyword match literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TaskQueryRepository(BaseRepository):
    TABLE = "tasks"
    ID = "task_id"
    MODEL = "models.task.Task"

    # ORDER BY clause for each sort key offered by TaskSearch
    ORDER_BY = {
        "position": "t.position, t.task_id",
        "priority": "CASE t.priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, t.position, t.task_id",
        "due": "t.due_date IS NULL, t.due_date, t.position, t.task_id",
        "newest": "t.created_at DESC, t.task_id DESC",
        "title": "t.title COLLATE NOCASE, t.task_id",
    }

    @classmethod
    def search_stage(cls, stage_id, keyword="", assignee_id=None, unassigned=False, label_id=None,
                     priority="", due_before=None, due_between=None, no_due_date=False, blocked=False,
                     inactive_since=None, sort="position"):
        """Returns: the stage's tasks that match every given condition, in the chosen order.

        due_before: ISO date; due dates strictly before it match (overdue).
        due_between: (first, last) ISO dates, both included (due soon).
        inactive_since: "YYYY-MM-DD HH:MM:SS" (UTC); no activity since then matches (stale).
        """
        sql = ["SELECT t.* FROM tasks t WHERE t.stage_id = ?"]
        params = [stage_id]

        if keyword:
            pattern = f"%{_escape_like(keyword)}%"
            # SQLite LIKE ignores case for English letters, as FR-18 requires
            sql.append("AND (t.title LIKE ? ESCAPE '\\' OR COALESCE(t.description, '') LIKE ? ESCAPE '\\')")
            params += [pattern, pattern]
        if unassigned:
            sql.append("AND t.assignee_id IS NULL")
        elif assignee_id is not None:
            sql.append("AND t.assignee_id = ?")
            params.append(assignee_id)
        if label_id is not None:
            sql.append("AND EXISTS (SELECT 1 FROM task_labels tl WHERE tl.task_id = t.task_id AND tl.label_id = ?)")
            params.append(label_id)
        if priority:
            sql.append("AND t.priority = ?")
            params.append(priority)
        if no_due_date:
            sql.append("AND t.due_date IS NULL")
        if due_before is not None:
            sql.append("AND t.due_date IS NOT NULL AND t.due_date < ?")
            params.append(due_before)
        if due_between is not None:
            sql.append("AND t.due_date BETWEEN ? AND ?")
            params += list(due_between)
        if blocked:
            sql.append("AND t.is_blocked = 1")
        if inactive_since is not None:
            sql.append("AND t.last_activity_at <= ?")
            params.append(inactive_since)

        sql.append("ORDER BY " + cls.ORDER_BY.get(sort, cls.ORDER_BY["position"]))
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
