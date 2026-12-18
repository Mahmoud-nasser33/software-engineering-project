"""NFR-04 (Reliability): a stage never exceeds its WIP limit under concurrent use.

Owner: Member C

SRS test method: "threaded test moving tasks into one free WIP place".
Success criterion: "limit never exceeded in 50 runs".

Each run starts several users at the same moment (a barrier releases all
threads together). They all try to take the single free place of a stage,
by moving a task there (FR-13) or by adding a new task to it (FR-10). Exactly
one request may succeed; the others must get a clean 409 "stage is full"
answer, never a crash (500).
"""
import threading

import pytest

from db import get_db
from models.stage import Stage
from support import add_member, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)

RUNS = 50
USERS = 4
WIP_LIMIT = 2


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    board_id = make_board(owner)
    users = [owner]
    for n in range(USERS - 1):
        user = make_user(f"Member {n}", email=f"member{n}@example.com")
        add_member(board_id, user, "member")
        users.append(user)
    todo = make_stage(board_id, "To Do", 1)
    review = make_stage(board_id, "Review", 2, wip_limit=WIP_LIMIT)
    make_stage(board_id, "Done", 3)
    # the Review stage starts one task short of its limit: exactly one free place
    make_task(review, owner, title="Already in review", position=1)
    tasks = [make_task(todo, owner, title=f"Task {n}", position=n + 1) for n in range(USERS)]
    return {"id": board_id, "users": users, "todo": todo, "review": review, "tasks": tasks}


def race(app, requests):
    """Send all requests at the same moment, each from its own client; returns their status codes."""
    start = threading.Barrier(len(requests))
    codes = [None] * len(requests)

    def worker(index, user_id, send):
        client = app.test_client()
        login(client, user_id)
        start.wait()
        codes[index] = send(client).status_code

    threads = [threading.Thread(target=worker, args=(i, user, send)) for i, (user, send) in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return codes


def review_count(board):
    return Stage.get(board["review"]).taskCount()


def reset(board):
    """Put every task except the first one back in To Do, so the next run has one free place again."""
    conn = get_db()
    conn.execute("DELETE FROM tasks WHERE stage_id = ? AND title LIKE 'New %'", (board["review"],))
    conn.execute(
        "UPDATE tasks SET stage_id = ? WHERE stage_id = ? AND title != 'Already in review'",
        (board["todo"], board["review"]),
    )
    conn.commit()


def test_concurrent_moves_never_exceed_the_wip_limit_in_50_runs(app, board):
    for run in range(RUNS):
        requests = [
            (user, lambda c, task_id=task_id: c.post(f"/tasks/{task_id}/move",
                                                     json={"stage_id": board["review"], "position": 0}))
            for user, task_id in zip(board["users"], board["tasks"])
        ]
        codes = race(app, requests)

        assert sorted(codes) == [200] + [409] * (USERS - 1), f"run {run}: {codes}"
        assert review_count(board) == WIP_LIMIT, f"run {run}: limit exceeded"
        reset(board)


def test_concurrent_task_creation_never_exceeds_the_wip_limit_in_50_runs(app, board):
    for run in range(RUNS):
        requests = [
            (user, lambda c, n=n: c.post("/tasks", json={"stage_id": board["review"], "title": f"New {n}"}))
            for n, user in enumerate(board["users"])
        ]
        codes = race(app, requests)

        assert sorted(codes) == [200] + [409] * (USERS - 1), f"run {run}: {codes}"
        assert review_count(board) == WIP_LIMIT, f"run {run}: limit exceeded"
        reset(board)
