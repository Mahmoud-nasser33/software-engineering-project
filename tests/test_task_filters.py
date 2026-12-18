"""Tests for the filter and sort strategies (FR-18, Bonus 1D: Strategy pattern).

Owner: Member C
"""
from datetime import date, datetime

import pytest

from models.task_search import TaskSearch
from repositories.task_filters import (
    SORTS, AssigneeFilter, BlockedFilter, BoardOrder, DueThisWeekFilter, FilterContext, KeywordFilter,
    LabelFilter, NoDueDateFilter, OverdueFilter, PriorityFilter, StaleFilter, TaskFilter, TaskSort,
    UnassignedFilter,
)
from repositories.task_query_repository import TaskQueryRepository
from support import make_board, make_stage, make_task, make_user

CONTEXT = FilterContext(today=date(2026, 12, 18), now=datetime(2026, 12, 18, 12, 0), stale_after_days=5)
ALL_FILTERS = [KeywordFilter("x"), AssigneeFilter(1), UnassignedFilter(), LabelFilter(2), PriorityFilter("High"),
               OverdueFilter(), DueThisWeekFilter(), NoDueDateFilter(), BlockedFilter(), StaleFilter()]


@pytest.mark.parametrize("strategy", ALL_FILTERS, ids=lambda s: type(s).__name__)
def test_every_filter_follows_the_same_interface(strategy):
    assert isinstance(strategy, TaskFilter)
    sql, params = strategy.condition(CONTEXT)
    assert sql.count("?") == len(params)            # values only as parameters


def test_values_never_appear_in_the_sql_text():
    sql, params = KeywordFilter("'; DROP TABLE tasks; --").condition(CONTEXT)
    assert "DROP" not in sql and params == ["%'; DROP TABLE tasks; --%"] * 2


def test_time_rules_use_the_context():
    assert OverdueFilter().condition(CONTEXT)[1] == ["2026-12-18"]
    assert DueThisWeekFilter().condition(CONTEXT)[1] == ["2026-12-18", "2026-12-25"]
    assert StaleFilter().condition(CONTEXT)[1] == ["2026-12-13 12:00:00"]


def test_only_time_rules_skip_the_completion_stage():
    hiding = {type(f).__name__ for f in ALL_FILTERS if f.hides_completion_stage}
    assert hiding == {"OverdueFilter", "DueThisWeekFilter", "StaleFilter"}


def test_every_sort_is_a_strategy_with_a_label():
    assert all(isinstance(s, TaskSort) and s.label and s.key == key for key, s in SORTS.items())
    assert list(SORTS)[0] == BoardOrder.key


def test_search_picks_one_strategy_per_chosen_value():
    search = TaskSearch({"q": "bug", "assignee": "me", "label": "4", "priority": "low", "due": "overdue",
                         "status": "blocked", "sort": "title"}, user_id=9)
    assert search.filters == [KeywordFilter("bug"), AssigneeFilter(9), LabelFilter(4), PriorityFilter("Low"),
                              OverdueFilter(), BlockedFilter()]
    assert search.sort_strategy is SORTS["title"]
    assert TaskSearch({}).filters == [] and TaskSearch({}).sort_strategy is SORTS["position"]


def test_a_new_strategy_works_without_changing_the_query_code(db):
    """Open/closed: a filter the repository has never seen is combined like the others."""

    class TitleStartsWith(TaskFilter):
        def __init__(self, prefix):
            self.prefix = prefix

        def condition(self, context):
            return "t.title LIKE ?", [self.prefix + "%"]

    owner = make_user()
    stage = make_stage(make_board(owner), "To Do", 1)
    make_task(stage, owner, title="Fix login", position=1)
    make_task(stage, owner, title="Write report", position=2)
    found = TaskQueryRepository.search_stage(stage, [TitleStartsWith("Fix")], context=CONTEXT)
    assert [t.title for t in found] == ["Fix login"]
