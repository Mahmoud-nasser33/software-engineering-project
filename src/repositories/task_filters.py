"""Filter and sort strategies for the Board View search (FR-18, Bonus 1D: Strategy pattern).

Owner: Member C

Strategy pattern: every way of narrowing the tasks of a stage is its own
class with the same interface, TaskFilter.condition(context), and every sort
order is a class with TaskSort.order_by(). TaskSearch (models/task_search.py)
picks the strategies the URL asks for; TaskQueryRepository combines them
into one SELECT without knowing which ones it got.

Why a Strategy here: FR-18 has ten interchangeable rules that can be combined
freely, and FR-20 (dashboard counters) and FR-24 (saved views) reuse them.
A new filter is a new class; the query code does not change (open/closed).

Each strategy returns an SQL fragment with ? placeholders plus its values,
so user input never becomes part of the SQL text. The fragments live here,
in the repository layer, because they are SQL (Bonus 1C).
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class FilterContext:
    """What the time-based rules need: today's local date, the UTC time now and the board's stale threshold."""
    today: date
    now: datetime
    stale_after_days: int


def _escape_like(text):
    """Make %, _ and \\ in the user's keyword match literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------- filters ----------

class TaskFilter(ABC):
    """Strategy interface: one rule that a task must meet to be shown."""

    #: True if no task of the completion stage can ever match (FR-14: done tasks are
    #: never overdue, due soon or stale), so that stage can skip the query.
    hides_completion_stage = False

    @abstractmethod
    def condition(self, context):
        """Returns: (sql, params): a condition on the tasks table aliased as t."""

    def __eq__(self, other):
        return type(self) is type(other) and vars(self) == vars(other)

    def __repr__(self):
        return f"{type(self).__name__}({vars(self)})"


class KeywordFilter(TaskFilter):
    """Keyword in the title or the description, ignoring case."""

    def __init__(self, keyword):
        self.keyword = keyword

    def condition(self, context):
        pattern = f"%{_escape_like(self.keyword)}%"
        # SQLite LIKE ignores case for English letters, as FR-18 requires
        return ("(t.title LIKE ? ESCAPE '\\' OR COALESCE(t.description, '') LIKE ? ESCAPE '\\')",
                [pattern, pattern])


class AssigneeFilter(TaskFilter):
    def __init__(self, user_id):
        self.user_id = user_id

    def condition(self, context):
        return "t.assignee_id = ?", [self.user_id]


class UnassignedFilter(TaskFilter):
    def condition(self, context):
        return "t.assignee_id IS NULL", []


class LabelFilter(TaskFilter):
    def __init__(self, label_id):
        self.label_id = label_id

    def condition(self, context):
        return "EXISTS (SELECT 1 FROM task_labels tl WHERE tl.task_id = t.task_id AND tl.label_id = ?)", \
            [self.label_id]


class PriorityFilter(TaskFilter):
    def __init__(self, priority):
        self.priority = priority

    def condition(self, context):
        return "t.priority = ?", [self.priority]


class OverdueFilter(TaskFilter):
    """The due day has ended (same rule as Task.isOverdue)."""
    hides_completion_stage = True

    def condition(self, context):
        return "t.due_date IS NOT NULL AND t.due_date < ?", [context.today.isoformat()]


class DueThisWeekFilter(TaskFilter):
    """Due today or in the next 7 days."""
    hides_completion_stage = True

    def condition(self, context):
        last_day = context.today + timedelta(days=7)
        return "t.due_date BETWEEN ? AND ?", [context.today.isoformat(), last_day.isoformat()]


class NoDueDateFilter(TaskFilter):
    def condition(self, context):
        return "t.due_date IS NULL", []


class BlockedFilter(TaskFilter):
    def condition(self, context):
        return "t.is_blocked = 1", []


class StaleFilter(TaskFilter):
    """No activity for the board's stale threshold (same rule as Task.isStale)."""
    hides_completion_stage = True

    def condition(self, context):
        cutoff = context.now - timedelta(days=context.stale_after_days)
        return "t.last_activity_at <= ?", [cutoff.strftime("%Y-%m-%d %H:%M:%S")]


# ---------- sort orders ----------

class TaskSort(ABC):
    """Strategy interface: one order for the tasks inside a stage."""
    key = ""
    label = ""

    @abstractmethod
    def order_by(self):
        """Returns: an ORDER BY clause on the tasks table aliased as t (fixed text, no user input)."""


class BoardOrder(TaskSort):
    key, label = "position", "Board order"

    def order_by(self):
        return "t.position, t.task_id"


class PrioritySort(TaskSort):
    key, label = "priority", "Priority (high first)"

    def order_by(self):
        return "CASE t.priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, t.position, t.task_id"


class DueDateSort(TaskSort):
    key, label = "due", "Due date (soonest first)"

    def order_by(self):
        return "t.due_date IS NULL, t.due_date, t.position, t.task_id"   # no due date goes last


class NewestSort(TaskSort):
    key, label = "newest", "Newest first"

    def order_by(self):
        return "t.created_at DESC, t.task_id DESC"


class TitleSort(TaskSort):
    key, label = "title", "Title (A to Z)"

    def order_by(self):
        return "t.title COLLATE NOCASE, t.task_id"


#: every sort order offered in the filter bar, by URL value, in menu order
SORTS = {sort.key: sort for sort in (BoardOrder(), PrioritySort(), DueDateSort(), NewestSort(), TitleSort())}
DEFAULT_SORT = BoardOrder.key
