"""Search, filter and sort tasks inside one board (FR-18, UC-17).

Owner: Member C

A TaskSearch is built from the Board View URL, for example
/boards/3?q=login&assignee=me&priority=High&due=overdue&status=blocked&sort=due
so a dashboard counter (FR-20) can open the board with a filter already applied.

Rules from the SRS:
- the keyword matches task titles and descriptions and ignores case;
- every filter works on the open board only (other boards are never searched);
- filters combine (AND); an unknown or invalid value is ignored, never an error;
- sorting changes the order inside each stage, never moves a task to another stage;
- the WIP counters keep the real totals, so the controller counts tasks with
  Stage.taskCount(), not from the filtered list.
"""
from datetime import date, datetime, timedelta, timezone

from db import get_db
from models.task import Task

# URL parameter names, in the order they appear in the filter bar
PARAMS = ("q", "assignee", "label", "priority", "due", "status", "sort")
MAX_KEYWORD_LENGTH = 100

DUE_CHOICES = {
    "overdue": "Overdue",
    "week": "Due in the next 7 days",
    "none": "No due date",
}
STATUS_CHOICES = {
    "blocked": "Blocked",
    "stale": "Stale",
}
# key -> (label shown in the dropdown, ORDER BY clause). The default keeps the board order.
SORTS = {
    "position": ("Board order", "t.position, t.task_id"),
    "priority": ("Priority (high first)",
                 "CASE t.priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, t.position, t.task_id"),
    "due": ("Due date (soonest first)", "t.due_date IS NULL, t.due_date, t.position, t.task_id"),
    "newest": ("Newest first", "t.created_at DESC, t.task_id DESC"),
    "title": ("Title (A to Z)", "t.title COLLATE NOCASE, t.task_id"),
}
DEFAULT_SORT = "position"


def _escape_like(text):
    """Make %, _ and \\ in the user's keyword match literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _positive_int(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


class TaskSearch:
    """The search, filters and sort order chosen in the Board View filter bar."""

    def __init__(self, args=None, user_id=None):
        """`args` is request.args (or any dict); `user_id` is the logged-in user, for assignee=me."""
        args = args or {}
        self.q = (args.get("q") or "").strip()[:MAX_KEYWORD_LENGTH]

        assignee = (args.get("assignee") or "").strip()
        if assignee == "me" and user_id is not None:
            self.assignee = "me"
            self.assignee_id = user_id
        elif assignee == "none":
            self.assignee = "none"
            self.assignee_id = None
        else:
            self.assignee_id = _positive_int(assignee)
            self.assignee = str(self.assignee_id) if self.assignee_id else ""

        self.label_id = _positive_int(args.get("label"))
        self.label = str(self.label_id) if self.label_id else ""

        priority = (args.get("priority") or "").strip().capitalize()
        self.priority = priority if priority in Task.PRIORITIES else ""

        due = (args.get("due") or "").strip().lower()
        self.due = due if due in DUE_CHOICES else ""

        status = (args.get("status") or "").strip().lower()
        self.status = status if status in STATUS_CHOICES else ""

        sort = (args.get("sort") or "").strip().lower()
        self.sort = sort if sort in SORTS else DEFAULT_SORT

    # ---------- state of the filter bar ----------

    @property
    def is_filtered(self):
        """True when at least one search or filter hides tasks (the sort order does not count)."""
        return bool(self.q or self.assignee or self.label or self.priority or self.due or self.status)

    @property
    def is_changed(self):
        """True when the board does not show the plain board order (a filter or a sort is chosen)."""
        return self.is_filtered or self.sort != DEFAULT_SORT

    def query_args(self):
        """The chosen values as a dict for url_for(), leaving out the empty ones and the default sort."""
        values = {"q": self.q, "assignee": self.assignee, "label": self.label, "priority": self.priority,
                  "due": self.due, "status": self.status}
        if self.sort != DEFAULT_SORT:
            values["sort"] = self.sort
        return {key: value for key, value in values.items() if value}

    # ---------- the query ----------

    def tasksFor(self, stage, stale_after_days, is_completion_stage=False, today=None, now=None):
        """Returns: the stage's tasks that match, in the chosen order.

        `today` (local date) and `now` (UTC datetime) can be passed by tests;
        they default to the current time, the same clock Task.isOverdue() and
        Task.isStale() use, so the filter and the card colours always agree.
        Tasks in the completion stage are never overdue, due soon or stale (FR-14).
        """
        if is_completion_stage and (self.due in ("overdue", "week") or self.status == "stale"):
            return []

        sql = ["SELECT t.* FROM tasks t WHERE t.stage_id = ?"]
        params = [stage.stage_id]

        if self.q:
            pattern = f"%{_escape_like(self.q)}%"
            # SQLite LIKE ignores case for English letters, as FR-18 requires
            sql.append("AND (t.title LIKE ? ESCAPE '\\' OR COALESCE(t.description, '') LIKE ? ESCAPE '\\')")
            params += [pattern, pattern]

        if self.assignee == "none":
            sql.append("AND t.assignee_id IS NULL")
        elif self.assignee_id is not None:
            sql.append("AND t.assignee_id = ?")
            params.append(self.assignee_id)

        if self.label_id is not None:
            sql.append("AND EXISTS (SELECT 1 FROM task_labels tl WHERE tl.task_id = t.task_id AND tl.label_id = ?)")
            params.append(self.label_id)

        if self.priority:
            sql.append("AND t.priority = ?")
            params.append(self.priority)

        today = today or date.today()
        if self.due == "none":
            sql.append("AND t.due_date IS NULL")
        elif self.due == "overdue":
            # overdue once the due day has ended (same rule as Task.isOverdue)
            sql.append("AND t.due_date IS NOT NULL AND t.due_date < ?")
            params.append(today.isoformat())
        elif self.due == "week":
            sql.append("AND t.due_date BETWEEN ? AND ?")
            params += [today.isoformat(), (today + timedelta(days=7)).isoformat()]

        if self.status == "blocked":
            sql.append("AND t.is_blocked = 1")
        elif self.status == "stale":
            now = now or datetime.now(timezone.utc).replace(tzinfo=None)  # last_activity_at is stored in UTC
            cutoff = now - timedelta(days=stale_after_days)
            sql.append("AND t.last_activity_at <= ?")
            params.append(cutoff.strftime("%Y-%m-%d %H:%M:%S"))

        sql.append("ORDER BY " + SORTS[self.sort][1])
        rows = get_db().execute(" ".join(sql), params).fetchall()
        return [Task.from_row(r) for r in rows]

    # ---------- choices for the dropdowns ----------

    @staticmethod
    def assigneeChoices(board_id):
        """Returns: list of {user_id, name}: the board's Owner and Team Members (who can be assigned)."""
        rows = get_db().execute(
            "SELECT u.user_id, u.name FROM board_memberships bm JOIN users u ON u.user_id = bm.user_id "
            "WHERE bm.board_id = ? AND bm.role IN ('owner', 'member') ORDER BY u.name",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def labelChoices(board_id):
        """Returns: list of {label_id, name, colour} for the board (labels come from FR-17)."""
        rows = get_db().execute(
            "SELECT label_id, name, colour FROM labels WHERE board_id = ? ORDER BY name COLLATE NOCASE",
            (board_id,),
        ).fetchall()
        return [dict(r) for r in rows]
