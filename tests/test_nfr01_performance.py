
"""NFR-01: Basic page-load performance measurements."""

import statistics
import time

from db import transaction
from models.board import Board
from models.user import User

EMAIL = "performance@example.com"
PASSWORD = "password123"
MEASUREMENTS = 20


def setup_user_and_board(app, client):
    client.post("/register", data={
        "name": "Performance Test",
        "email": EMAIL,
        "password": PASSWORD,
        "confirm": PASSWORD,
    })

    with app.app_context():
        user = User.findByEmail(EMAIL)
        with transaction():
            board = Board.create(
                "Performance Board", None, 1, user.user_id
            )
        board_id = board.board_id

    return board_id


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
    assert percentage >= 95, f"{name}: fewer than 95% met the 2-second limit"


def test_nfr01_dashboard_and_board_load_performance(app, client):
    board_id = setup_user_and_board(app, client)

    dashboard_times = measure_page(client, "/")
    board_times = measure_page(client, f"/boards/{board_id}")

    check_results("Dashboard", dashboard_times)
    check_results("Board", board_times)
