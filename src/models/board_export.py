"""BoardExport: a board's tasks as CSV (FR-26, bonus).

Owner: Member A

Exports exactly the tasks the Board View shows for the same search, filters
and sort (FR-18), stage by stage, so "what I see is what I download". Uses
only the standard csv module and other models; it runs no SQL itself.
"""
import csv
import io

from models.checklist_item import ChecklistItem
from models.label import Label
from models.stage import Stage
from models.task_search import TaskSearch

COLUMNS = ("Stage", "Title", "Description", "Priority", "Assignee", "Due date",
           "Blocked", "Blocked reason", "Labels", "Checklist", "Created", "Last activity")

# a cell starting with one of these is a formula in Excel / Sheets (CSV injection)
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


class BoardExport:
    def __init__(self, board, args, user_id):
        self.board = board
        self.search = TaskSearch(args, user_id)

    def rows(self):
        """Returns: list of (stage, task) in Board View order, filtered like the Board View."""
        stages = Stage.forBoard(self.board.board_id)
        return [(stage, task)
                for index, stage in enumerate(stages)
                for task in self.search.tasksFor(stage, self.board.stale_after_days,
                                                 is_completion_stage=index == len(stages) - 1)]

    def filename(self):
        name = "".join(c if c.isalnum() else "-" for c in self.board.name).strip("-") or "board"
        return f"{name}-tasks.csv"

    def toCsv(self):
        """Returns: the CSV text with a header row (UTF-8 BOM added so Excel shows non-English names)."""
        rows = self.rows()
        ids = [task.task_id for _stage, task in rows]
        progress = ChecklistItem.progressForTasks(ids)
        labels = Label.forTasks(ids)
        people = {p["user_id"]: p["name"] for p in TaskSearch.assigneeChoices(self.board.board_id)}

        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        for stage, task in rows:
            done, total = progress.get(task.task_id, (0, 0))
            writer.writerow([_safe(v) for v in (
                stage.name, task.title, task.description, task.priority,
                people.get(task.assignee_id, ""), task.due_date,
                "Yes" if task.is_blocked else "No", task.blocked_reason,
                ", ".join(label["name"] for label in labels.get(task.task_id, [])),
                f"{done}/{total}" if total else "",
                str(task.created_at or "")[:16], str(task.last_activity_at or "")[:16],
            )])
        return "\ufeff" + out.getvalue()
