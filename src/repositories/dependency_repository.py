"""DependencyRepository: all SQL for the task_dependencies table (FR-25, Bonus 1C).

Owner: Member C

One row means "task_id waits for blocker_id": task_id cannot enter its
board's completion stage until blocker_id is in the completion stage.
The rules (same board, no cycles, no duplicates) are in models/task_dependency.py.
"""
from repositories.base import BaseRepository

# a task is finished when it sits in the rightmost stage of its board (FR-08)
_FINISHED = (
    "s.position = (SELECT MAX(position) FROM stages WHERE board_id = s.board_id)"
)


class DependencyRepository(BaseRepository):
    TABLE = "task_dependencies"
    ID = "task_id"

    @classmethod
    def exists(cls, task_id, blocker_id):
        row = cls._db().execute(
            "SELECT 1 FROM task_dependencies WHERE task_id = ? AND blocker_id = ?", (task_id, blocker_id)
        ).fetchone()
        return row is not None

    @classmethod
    def add(cls, task_id, blocker_id):
        cls._execute("INSERT INTO task_dependencies (task_id, blocker_id) VALUES (?, ?)", (task_id, blocker_id))

    @classmethod
    def remove(cls, task_id, blocker_id):
        """Returns: True if the link existed."""
        cursor = cls._execute(
            "DELETE FROM task_dependencies WHERE task_id = ? AND blocker_id = ?", (task_id, blocker_id)
        )
        return cursor.rowcount > 0

    @classmethod
    def edges_on_board(cls, board_id):
        """Returns: every (task_id, blocker_id) pair of the board, for the cycle check."""
        rows = cls._db().execute(
            "SELECT d.task_id, d.blocker_id FROM task_dependencies d "
            "JOIN tasks t ON t.task_id = d.task_id JOIN stages s ON s.stage_id = t.stage_id "
            "WHERE s.board_id = ?",
            (board_id,),
        ).fetchall()
        return [(r["task_id"], r["blocker_id"]) for r in rows]

    @classmethod
    def blockers_of(cls, task_id):
        """Returns: list of {task_id, title, stage_name, finished} for the tasks this task waits for."""
        rows = cls._db().execute(
            f"SELECT t.task_id, t.title, s.name AS stage_name, {_FINISHED} AS finished "
            "FROM task_dependencies d JOIN tasks t ON t.task_id = d.blocker_id "
            "JOIN stages s ON s.stage_id = t.stage_id "
            "WHERE d.task_id = ? ORDER BY finished, t.title COLLATE NOCASE",
            (task_id,),
        ).fetchall()
        return [dict(r, finished=bool(r["finished"])) for r in rows]

    @classmethod
    def dependents_of(cls, task_id):
        """Returns: list of {task_id, title} for the tasks waiting for this task."""
        rows = cls._db().execute(
            "SELECT t.task_id, t.title FROM task_dependencies d JOIN tasks t ON t.task_id = d.task_id "
            "WHERE d.blocker_id = ? ORDER BY t.title COLLATE NOCASE",
            (task_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def unfinished_blockers(cls, task_id):
        """Returns: titles of the tasks this task waits for that are not in the completion stage yet."""
        rows = cls._db().execute(
            "SELECT t.title FROM task_dependencies d JOIN tasks t ON t.task_id = d.blocker_id "
            f"JOIN stages s ON s.stage_id = t.stage_id WHERE d.task_id = ? AND NOT ({_FINISHED}) "
            "ORDER BY t.title COLLATE NOCASE",
            (task_id,),
        ).fetchall()
        return [r["title"] for r in rows]

    @classmethod
    def candidates_for(cls, task_id):
        """Returns: list of {task_id, title} of the other tasks on the same board that are not linked yet."""
        rows = cls._db().execute(
            "SELECT t.task_id, t.title FROM tasks t JOIN stages s ON s.stage_id = t.stage_id "
            "WHERE s.board_id = (SELECT s2.board_id FROM tasks t2 JOIN stages s2 ON s2.stage_id = t2.stage_id "
            "                    WHERE t2.task_id = ?) "
            "AND t.task_id != ? "
            "AND t.task_id NOT IN (SELECT blocker_id FROM task_dependencies WHERE task_id = ?) "
            "ORDER BY t.title COLLATE NOCASE",
            (task_id, task_id, task_id),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def board_of_task(cls, task_id):
        """Returns: the board id of a task, or None if the task does not exist."""
        return cls._scalar(
            "SELECT s.board_id FROM tasks t JOIN stages s ON s.stage_id = t.stage_id WHERE t.task_id = ?",
            (task_id,),
        )
