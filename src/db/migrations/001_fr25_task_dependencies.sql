-- FR-25 task dependencies (Bonus 2, Member C).
-- Runs on every start, so a database created before FR-25 gets the table too.
-- Keep every statement idempotent (IF NOT EXISTS).

-- task_id cannot enter the completion stage while blocker_id is unfinished
CREATE TABLE IF NOT EXISTS task_dependencies (
    task_id     INTEGER  NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    blocker_id  INTEGER  NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (task_id, blocker_id),
    CHECK (task_id != blocker_id)                          -- a task cannot wait for itself
);
CREATE INDEX IF NOT EXISTS idx_dependencies_blocker ON task_dependencies(blocker_id);
