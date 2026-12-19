-- FR-22 notifications (Bonus 2, Member A).
-- Runs on every start, so a database created before FR-22 gets the table too.
-- Keep every statement idempotent (IF NOT EXISTS).

CREATE TABLE IF NOT EXISTS notifications (
    notification_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER  NOT NULL REFERENCES users(user_id)  ON DELETE CASCADE,  -- who is told
    actor_id         INTEGER  REFERENCES users(user_id)  ON DELETE SET NULL,         -- who did it
    board_id         INTEGER  REFERENCES boards(board_id) ON DELETE CASCADE,
    task_id          INTEGER  REFERENCES tasks(task_id)   ON DELETE CASCADE,
    kind             TEXT     NOT NULL CHECK (kind IN ('assigned', 'mentioned', 'invited')),
    message          TEXT     NOT NULL,
    is_read          INTEGER  NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read, created_at DESC);
