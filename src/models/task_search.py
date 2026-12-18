"""Search, filter and sort tasks inside one board (FR-18, UC-17).

Owner: Member C

A TaskSearch is built from the Board View URL, for example
/boards/3?q=login&assignee=me&priority=High&due=overdue&status=blocked&sort=due
so a dashboard counter (FR-20) can open the board with a filter already applied.

TaskSearch is the context of a Strategy pattern (Bonus 1D): it reads the URL,
picks one filter strategy per chosen value and one sort strategy
(repositories/task_filters.py), and lets TaskQueryRepository run them. It
holds the rules, not the SQL (Bonus 1C).

Rules from the SRS:
- the keyword matches task titles and descriptions and ignores case;
- every filter works on the open board only (other boards are never searched);
- filters combine (AND); an unknown or invalid value is ignored, never an error;
- sorting changes the order inside each stage, never moves a task to another stage;
- the WIP counters keep the real totals, so the controller counts tasks with
  Stage.taskCount(), not from the filtered list.
"""
from datetime import date, datetime, timezone

from models.task import Task
from repositories.task_filters import (
    DEFAULT_SORT, SORTS, AssigneeFilter, BlockedFilter, DueThisWeekFilter, FilterContext, KeywordFilter,
    LabelFilter, NoDueDateFilter, OverdueFilter, PriorityFilter, StaleFilter, UnassignedFilter,
)
from repositories.task_query_repository import TaskQueryRepository

# URL parameter names, in the order they appear in the filter bar
PARAMS = ("q", "assignee", "label", "priority", "due", "status", "sort")
MAX_KEYWORD_LENGTH = 100

# URL value -> (text in the dropdown, filter strategy class)
DUE_FILTERS = {
    "overdue": ("Overdue", OverdueFilter),
    "week": ("Due in the next 7 days", DueThisWeekFilter),
    "none": ("No due date", NoDueDateFilter),
}
STATUS_FILTERS = {
    "blocked": ("Blocked", BlockedFilter),
    "stale": ("Stale", StaleFilter),
}
DUE_CHOICES = {key: text for key, (text, _strategy) in DUE_FILTERS.items()}
STATUS_CHOICES = {key: text for key, (text, _strategy) in STATUS_FILTERS.items()}

__all__ = ["TaskSearch", "PARAMS", "DUE_CHOICES", "STATUS_CHOICES", "SORTS", "DEFAULT_SORT"]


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
        self.filters = []      # the chosen filter strategies, all must match

        self.q = (args.get("q") or "").strip()[:MAX_KEYWORD_LENGTH]
        if self.q:
            self.filters.append(KeywordFilter(self.q))

        assignee = (args.get("assignee") or "").strip()
        self.assignee = ""
        if assignee == "me" and user_id is not None:
            self.assignee = "me"
            self.filters.append(AssigneeFilter(user_id))
        elif assignee == "none":
            self.assignee = "none"
            self.filters.append(UnassignedFilter())
        elif _positive_int(assignee):
            self.assignee = str(_positive_int(assignee))
            self.filters.append(AssigneeFilter(_positive_int(assignee)))

        label_id = _positive_int(args.get("label"))
        self.label = str(label_id) if label_id else ""
        if label_id:
            self.filters.append(LabelFilter(label_id))

        priority = (args.get("priority") or "").strip().capitalize()
        self.priority = priority if priority in Task.PRIORITIES else ""
        if self.priority:
            self.filters.append(PriorityFilter(self.priority))

        due = (args.get("due") or "").strip().lower()
        self.due = due if due in DUE_FILTERS else ""
        if self.due:
            self.filters.append(DUE_FILTERS[self.due][1]())

        status = (args.get("status") or "").strip().lower()
        self.status = status if status in STATUS_FILTERS else ""
        if self.status:
            self.filters.append(STATUS_FILTERS[self.status][1]())

        sort = (args.get("sort") or "").strip().lower()
        self.sort = sort if sort in SORTS else DEFAULT_SORT
        self.sort_strategy = SORTS[self.sort]

    # ---------- state of the filter bar ----------

    @property
    def is_filtered(self):
        """True when at least one search or filter hides tasks (the sort order does not count)."""
        return bool(self.filters)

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
        if is_completion_stage and any(f.hides_completion_stage for f in self.filters):
            return []
        context = FilterContext(
            today=today or date.today(),
            now=now or datetime.now(timezone.utc).replace(tzinfo=None),   # last_activity_at is stored in UTC
            stale_after_days=stale_after_days,
        )
        return TaskQueryRepository.search_stage(stage.stage_id, self.filters, self.sort_strategy, context)

    # ---------- choices for the dropdowns ----------

    @staticmethod
    def assigneeChoices(board_id):
        """Returns: list of {user_id, name}: the board's Owner and Team Members (who can be assigned)."""
        return TaskQueryRepository.assignee_choices(board_id)

    @staticmethod
    def labelChoices(board_id):
        """Returns: list of {label_id, name, colour} for the board (labels come from FR-17)."""
        return TaskQueryRepository.label_choices(board_id)
