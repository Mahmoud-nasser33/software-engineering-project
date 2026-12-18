"""TaskDependency: "this task waits for that task" (FR-25, bonus requirement).

Owner: Member C

FR-25: a Board Owner or Team Member can mark a task as blocked by another
task on the same board. While any of its blockers is unfinished (not in the
completion stage), the task cannot be moved into the completion stage. A
link that would make a cycle (A waits for B, B waits for C, C waits for A)
is refused, because none of those tasks could ever be completed.

This class keeps the rules; DependencyRepository runs the SQL (Bonus 1C).
Methods that change data do not commit: the controller wraps them in a
transaction together with the activity log entry (NFR-04).
"""
from repositories.dependency_repository import DependencyRepository

MAX_BLOCKERS = 20


class TaskDependency:

    @staticmethod
    def add(task, blocker_id):
        """Make `task` wait for the task `blocker_id`. Raises ValueError with a readable message."""
        blocker_board = DependencyRepository.board_of_task(blocker_id)
        if blocker_board is None:
            raise ValueError("That task no longer exists.")
        if blocker_id == task.task_id:
            raise ValueError("A task cannot wait for itself.")
        task_board = DependencyRepository.board_of_task(task.task_id)
        if blocker_board != task_board:
            raise ValueError("A task can only wait for a task on the same board.")
        if DependencyRepository.exists(task.task_id, blocker_id):
            raise ValueError("This task already waits for that task.")
        if len(DependencyRepository.blockers_of(task.task_id)) >= MAX_BLOCKERS:
            raise ValueError(f"A task can wait for at most {MAX_BLOCKERS} tasks.")
        if TaskDependency.wouldMakeCycle(task.task_id, blocker_id, DependencyRepository.edges_on_board(task_board)):
            raise ValueError("This would make a circle of tasks waiting for each other, so none could be finished.")
        DependencyRepository.add(task.task_id, blocker_id)

    @staticmethod
    def remove(task, blocker_id):
        """Returns: True if the link existed and was removed."""
        return DependencyRepository.remove(task.task_id, blocker_id)

    @staticmethod
    def wouldMakeCycle(task_id, blocker_id, edges):
        """Returns: True if adding "task_id waits for blocker_id" closes a cycle.

        edges is a list of existing (waiting_task, blocker) pairs. The new link
        closes a cycle exactly when blocker_id already waits, directly or
        through other tasks, for task_id. Depth-first search, iterative so a
        long chain cannot hit Python's recursion limit.
        """
        waits_for = {}
        for waiting, blocker in edges:
            waits_for.setdefault(waiting, []).append(blocker)

        stack, seen = [blocker_id], set()
        while stack:
            current = stack.pop()
            if current == task_id:
                return True
            if current in seen:
                continue
            seen.add(current)
            stack.extend(waits_for.get(current, []))
        return False

    @staticmethod
    def unfinishedBlockers(task):
        """Returns: titles of the tasks `task` still waits for (empty list = it may be completed)."""
        return DependencyRepository.unfinished_blockers(task.task_id)

    @staticmethod
    def panelFor(task):
        """Returns: what the task panel shows: blockers, tasks waiting for this one, tasks that can be added."""
        return {
            "blockers": DependencyRepository.blockers_of(task.task_id),
            "dependents": DependencyRepository.dependents_of(task.task_id),
            "candidates": DependencyRepository.candidates_for(task.task_id),
            "max_blockers": MAX_BLOCKERS,
        }
