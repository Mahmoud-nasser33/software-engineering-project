"""Numbers shown on the dashboard (FR-20).

Owner: jana

Each counter is one Board View filter (FR-18) applied to every active board of
the user, so the number on the dashboard is always the same number the board
shows when the counter is clicked. The rules (overdue, due in 7 days, Blocked,
Stale, and the completion stage that never counts) live in TaskSearch and are
not repeated here.

All five counters look at the user's own tasks (assignee=me), as in the design
(Figure 4.3.3: "counters for the user's assigned, overdue, due-in-7-days,
Blocked and Stale tasks").
"""
from models.stage import Stage
from models.task_search import TaskSearch

# key, text on the card, Board View filter, colour class used when the number is not 0
COUNTERS = (
    ("assigned", "Assigned to me", {"assignee": "me"}, ""),
    ("overdue", "Overdue", {"assignee": "me", "due": "overdue"}, "is-red"),
    ("due_soon", "Due in 7 days", {"assignee": "me", "due": "week"}, "is-amber"),
    ("blocked", "Blocked", {"assignee": "me", "status": "blocked"}, "is-red"),
    ("stale", "Stale", {"assignee": "me", "status": "stale"}, ""),
)


class DashboardStats:
    @staticmethod
    def forUser(user_id, boards):
        """Returns: {key: {"count": total, "board_id": board with the most matches or None}}.

        `boards` is the list of boards to look at (the caller leaves out archived ones).
        """
        result = {}
        for key, _label, args, _css in COUNTERS:
            search = TaskSearch(args, user_id)
            per_board = {}
            for board in boards:
                stages = Stage.forBoard(board.board_id)
                found = 0
                for index, stage in enumerate(stages):
                    found += len(search.tasksFor(
                        stage, board.stale_after_days,
                        is_completion_stage=index == len(stages) - 1,
                    ))
                if found:
                    per_board[board.board_id] = found
            top = max(per_board, key=per_board.get) if per_board else None
            result[key] = {"count": sum(per_board.values()), "board_id": top}
        return result
