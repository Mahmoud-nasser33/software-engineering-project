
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


def measure_action(action):
    """Runs one action MEASUREMENTS times and returns the times in seconds."""
    times = []

    for number in range(MEASUREMENTS):
        start = time.perf_counter()
        response = action(number)
        elapsed = time.perf_counter() - start

        assert response.status_code == 200, response.get_data(as_text=True)
        times.append(elapsed)

    return times


def test_nfr01_create_task_performance(app, client):
    board_ids = setup_performance_data(app, client)
    with app.app_context():
        stage_id = Stage.forBoard(board_ids[0])[0].stage_id

    times = measure_action(lambda n: client.post("/tasks", json={
        "stage_id": stage_id,
        "title": f"Timed task {n}",
        "description": "Created while measuring NFR-01",
        "priority": "Medium",
    }))

    check_results("Create task (board with 200 tasks)", times)


def test_nfr01_edit_task_performance(app, client):
    board_ids = setup_performance_data(app, client)
    with app.app_context():
        first_stage = Stage.forBoard(board_ids[0])[0]
        task_id = Task.forStage(first_stage.stage_id)[0].task_id

    def edit(number):
        with app.app_context():
            stamp = str(Task.get(task_id).updated_at)
        return client.post(f"/tasks/{task_id}/edit", json={
            "title": f"Edited title {number}",
            "description": "Edited while measuring NFR-01",
            "priority": "High",
            "due_date": "",
            "updated_at": stamp,
        })

    times = measure_action(edit)

    check_results("Edit task (board with 200 tasks)", times)


def test_nfr01_move_task_performance(app, client):
    board_ids = setup_performance_data(app, client)
    with app.app_context():
        stages = Stage.forBoard(board_ids[0])
        first_id, second_id = stages[0].stage_id, stages[1].stage_id
        task_id = Task.forStage(first_id)[0].task_id

    times = measure_action(lambda n: client.post(
        f"/tasks/{task_id}/move",
        json={"stage_id": second_id if n % 2 == 0 else first_id, "position": 0},
    ))

    check_results("Move task (board with 200 tasks)", times)
