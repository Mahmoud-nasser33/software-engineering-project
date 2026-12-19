# NFR-01: Performance

**Requirement:** pages and actions respond within 2 seconds.

**Method:** `tests/test_nfr01_performance.py` seeds 10 boards (one with 200 tasks) and measures each page or action 20 times with `time.perf_counter()`. A run passes if at least 95% of the measurements are within 2 seconds and none exceeds 4 seconds.

| Page or action (20 runs each) | Average | Maximum | Within 2 s |
|---|---|---|---|
| Dashboard (10 boards) | 0.046 s | 0.089 s | 100% |
| Board view (200 tasks) | 0.106 s | 0.189 s | 100% |
| Create task | 0.017 s | 0.021 s | 100% |
| Edit task | 0.017 s | 0.020 s | 100% |
| Move task | 0.016 s | 0.025 s | 100% |

**Result:** passed. The slowest measurement was 0.189 s, far below the 2-second limit.

**How to reproduce:** `python -m pytest tests/test_nfr01_performance.py -q -s`