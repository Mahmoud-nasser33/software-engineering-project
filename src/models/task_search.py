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

from models.task import Task
from repositories.task_query_repository import TaskQueryRepository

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
# key -> (label shown in the dropdown,). The default keeps the board order;
# the matching ORDER BY clauses are in TaskQueryRepository.
SORTS = {
    "position": ("Board order",),
    "priority": ("Priority (high first)",),
    "due": ("Due date (soonest first)",),
    "newest": ("Newest first",),
    "title": ("Title (A to Z)",),
}
DEFAULT_SORT = "position"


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

        today = today or date.today()
        criteria = {"keyword": self.q, "priority": self.priority, "sort": self.sort}
        if self.assignee == "none":
            criteria["unassigned"] = True
        elif self.assignee_id is not None:
            criteria["assignee_id"] = self.assignee_id
        if self.label_id is not None:
            criteria["label_id"] = self.label_id

        if self.due == "none":
            criteria["no_due_date"] = True
        elif self.due == "overdue":
            # overdue once the due day has ended (same rule as Task.isOverdue)
            criteria["due_before"] = today.isoformat()
        elif self.due == "week":
            criteria["due_between"] = (today.isoformat(), (today + timedelta(days=7)).isoformat())

        if self.status == "blocked":
            criteria["blocked"] = True
        elif self.status == "stale":
            now = now or datetime.now(timezone.utc).replace(tzinfo=None)  # last_activity_at is stored in UTC
            criteria["inactive_since"] = (now - timedelta(days=stale_after_days)).strftime("%Y-%m-%d %H:%M:%S")

        return TaskQueryRepository.search_stage(stage.stage_id, **criteria)

    # ---------- choices for the dropdowns ----------

    @staticmethod
    def assigneeChoices(board_id):
        """Returns: list of {user_id, name}: the board's Owner and Team Members (who can be assigned)."""
        return TaskQueryRepository.assignee_choices(board_id)

    @staticmethod
    def labelChoices(board_id):
        """Returns: list of {label_id, name, colour} for the board (labels come from FR-17)."""
        return TaskQueryRepository.label_choices(board_id)
