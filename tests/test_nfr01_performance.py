
"""NFR-01: Page-load performance with 10 boards and 200 tasks."""

import statistics
import time

from db import transaction
from models.board import Board
from models.stage import Stage
from models.task import Task
from models.user import User

EMAIL = "performance@example.com"
PASSWORD = "password123"
MEASUREMENTS = 20


def setup_performance_data(app, client):
    client.post("/register", data={
        "name": "Performance Test",
        "email": EMAIL,
        "password": PASSWORD,
        "confirm": PASSWORD,
    })

    with app.app_context():
        user = User.findByEmail(EMAIL)

        with transaction():
            board_ids = []

            for index in range(10):
                board = Board.create(
                    f"Performance Board {index + 1}",
                    None,
                    1,
                    user.user_id,
                )
                board_ids.append(board.board_id)

                if index == 0:
                    stages = Stage.forBoard(board.board_id)
                    first_stage = stages[0]

                    for task_number in range(200):
                        Task.create(
                            first_stage,
                            user.user_id,
                            f"Performance Task {task_number + 1}",
                            "Task created for NFR-01 performance testing",
                            "Medium",
                        )

    return board_ids


def measure_page(client, url):
    times = []

    for _ in range(MEASUREMENTS):
        start = time.perf_counter()
        response = client.get(url)
        elapsed = time.perf_counter() - start

        assert response.status_code == 200
        times.append(elapsed)

    return times


def check_results(name, times):
    within_limit = sum(t <= 2.0 for t in times)
    percentage = within_limit / len(times) * 100

    print(f"\n{name}")
    print(f"Average: {statistics.mean(times):.3f}s")
    print(f"Maximum: {max(times):.3f}s")
    print(f"Within 2 seconds: {percentage:.1f}%")

    assert max(times) <= 4.0, f"{name}: measurement exceeded 4 seconds"
    assert percentage >= 95, (
        f"{name}: fewer than 95% met the 2-second limit"
    )


def test_nfr01_dashboard_and_board_load_performance(app, client):
    board_ids = setup_performance_data(app, client)

    dashboard_times = measure_page(client, "/")
    board_times = measure_page(client, f"/boards/{board_ids[0]}")

    check_results("Dashboard with 10 boards", dashboard_times)
    check_results("Board with 200 tasks", board_times)
