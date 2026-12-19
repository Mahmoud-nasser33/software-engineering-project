-- Team Task & Kanban Management Board - SQLite schema (Design Document 4.4.1)
-- Run with: sqlite3 kanban.db < schema.sql
-- Values that change with time (overdue, due soon, stale, "3/5" WIP counter,
-- checklist "2/4") are NOT stored; the models calculate them when a page loads.

PRAGMA foreign_keys = ON;

-- 1. users ------------------------------------------------------------------
CREATE TABLE users (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    email          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash  TEXT    NOT NULL,
    avatar         TEXT,                                   -- file name in src/static/avatars
    system_role    TEXT    NOT NULL DEFAULT 'user' CHECK (system_role IN ('user', 'admin')),
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. password_reset_tokens (FR-02) -----------------------------------------
CREATE TABLE password_reset_tokens (
    token       TEXT     PRIMARY KEY,
    user_id     INTEGER  NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME NOT NULL,                         -- created_at + 15 minutes
    is_used     INTEGER  NOT NULL DEFAULT 0 CHECK (is_used IN (0, 1))
);

-- 3. board_templates (FR-05) - read-only seed data -------------------------
CREATE TABLE board_templates (
    template_id     INTEGER PRIMARY KEY,
    name            TEXT    NOT NULL UNIQUE,
    default_stages  TEXT    NOT NULL                       -- JSON array, e.g. ["To Do","In Progress","Done"]
);

-- 4. boards (FR-04) --------------------------------------------------------
CREATE TABLE boards (
    board_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 60),
    description       TEXT,
    template_id       INTEGER REFERENCES board_templates(template_id),
    is_archived       INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    stale_after_days  INTEGER NOT NULL DEFAULT 5 CHECK (stale_after_days BETWEEN 2 AND 30),
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 5. board_memberships (FR-07) - association User <-> Board -----------------
CREATE TABLE board_memberships (
    board_id   INTEGER  NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    user_id    INTEGER  NOT NULL REFERENCES users(user_id)   ON DELETE CASCADE,
    role       TEXT     NOT NULL CHECK (role IN ('owner', 'member', 'viewer')),
    joined_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (board_id, user_id)
);
-- exactly one Board Owner per board
CREATE UNIQUE INDEX one_owner_per_board ON board_memberships(board_id) WHERE role = 'owner';

-- 6. invitations (FR-06) ---------------------------------------------------
CREATE TABLE invitations (
    invitation_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id       INTEGER  NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    inviter_id     INTEGER  NOT NULL REFERENCES users(user_id),
    invitee_id     INTEGER  NOT NULL REFERENCES users(user_id),
    role           TEXT     NOT NULL CHECK (role IN ('member', 'viewer')),
    status         TEXT     NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'accepted', 'declined', 'expired', 'cancelled')),
    sent_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at     DATETIME NOT NULL                       -- sent_at + 7 days
);
-- at most one open invitation per user per board
CREATE UNIQUE INDEX one_pending_invite ON invitations(board_id, invitee_id) WHERE status = 'pending';

-- 7. stages (FR-08, FR-09) -------------------------------------------------
-- The completion stage is the one with the highest position (rightmost), so it is not stored.
CREATE TABLE stages (
    stage_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id   INTEGER NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    name       TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    position   INTEGER NOT NULL,
    wip_limit  INTEGER CHECK (wip_limit IS NULL OR wip_limit > 0),   -- NULL = no limit
    UNIQUE (board_id, name)
);

-- 8. tasks (FR-10 to FR-14) ------------------------------------------------
CREATE TABLE tasks (
    task_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    -- CASCADE only matters when a whole board is deleted; deleting a single stage
    -- that still holds tasks is refused by Stage.delete() in the model (FR-08).
    stage_id          INTEGER  NOT NULL REFERENCES stages(stage_id) ON DELETE CASCADE,
    assignee_id       INTEGER  REFERENCES users(user_id) ON DELETE SET NULL,
    created_by        INTEGER  NOT NULL REFERENCES users(user_id),
    title             TEXT     NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 100),
    description       TEXT,
    priority          TEXT     NOT NULL DEFAULT 'Medium' CHECK (priority IN ('Low', 'Medium', 'High')),
    due_date          DATE,
    position          INTEGER  NOT NULL,
    is_blocked        INTEGER  NOT NULL DEFAULT 0 CHECK (is_blocked IN (0, 1)),
    blocked_reason    TEXT     CHECK (blocked_reason IS NULL OR length(blocked_reason) <= 100),
    last_activity_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- a blocked task must have a reason; an unblocked task has none
    CHECK ((is_blocked = 1 AND length(trim(COALESCE(blocked_reason, ''))) > 0)
        OR (is_blocked = 0 AND blocked_reason IS NULL))
);
CREATE INDEX idx_tasks_stage    ON tasks(stage_id, position);
CREATE INDEX idx_tasks_assignee ON tasks(assignee_id);

-- 9. checklist_items (FR-15) -----------------------------------------------
CREATE TABLE checklist_items (
    item_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id   INTEGER NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    text      TEXT    NOT NULL CHECK (length(trim(text)) > 0),
    is_done   INTEGER NOT NULL DEFAULT 0 CHECK (is_done IN (0, 1)),
    position  INTEGER NOT NULL
);

-- 10. labels (FR-17) -------------------------------------------------------
CREATE TABLE labels (
    label_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id  INTEGER NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    name      TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    colour    TEXT    NOT NULL,                            -- hex code, e.g. #E53935
    UNIQUE (board_id, name COLLATE NOCASE)                 -- duplicate name reuses the existing label
);

-- 11. task_labels - link table Task <-> Label ------------------------------
CREATE TABLE task_labels (
    task_id   INTEGER NOT NULL REFERENCES tasks(task_id)   ON DELETE CASCADE,
    label_id  INTEGER NOT NULL REFERENCES labels(label_id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, label_id)
);

-- 12. comments (FR-16) -----------------------------------------------------
CREATE TABLE comments (
    comment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER  NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    author_id   INTEGER  NOT NULL REFERENCES users(user_id),
    content     TEXT     NOT NULL CHECK (length(trim(content)) > 0),
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at   DATETIME
);

-- 13. comment_mentions - link table Comment <-> mentioned User -------------
CREATE TABLE comment_mentions (
    comment_id  INTEGER NOT NULL REFERENCES comments(comment_id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(user_id)       ON DELETE CASCADE,
    PRIMARY KEY (comment_id, user_id)
);

-- 14. activity_log (FR-19) - append-only -----------------------------------
CREATE TABLE activity_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id     INTEGER  NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    user_id      INTEGER  NOT NULL REFERENCES users(user_id),
    task_id      INTEGER  REFERENCES tasks(task_id) ON DELETE SET NULL,  -- entry survives task deletion
    action_type  TEXT     NOT NULL,                        -- e.g. task_created, task_moved, task_blocked
    details      TEXT     NOT NULL,                        -- readable message, keeps the task's title
    timestamp    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_log_board_time ON activity_log(board_id, timestamp DESC);

-- No user (not even the Owner or Admin) can edit or delete a log entry.
-- The only change allowed is task_id becoming NULL when its task is deleted.
CREATE TRIGGER activity_log_no_update BEFORE UPDATE ON activity_log
WHEN NEW.task_id IS NOT NULL
  OR NEW.log_id IS NOT OLD.log_id OR NEW.board_id IS NOT OLD.board_id
  OR NEW.user_id IS NOT OLD.user_id OR NEW.action_type IS NOT OLD.action_type
  OR NEW.details IS NOT OLD.details OR NEW.timestamp IS NOT OLD.timestamp
BEGIN SELECT RAISE(ABORT, 'activity_log is append-only'); END;
-- Deletion is refused except when the whole board is being deleted (cascade).
CREATE TRIGGER activity_log_no_delete BEFORE DELETE ON activity_log
WHEN EXISTS (SELECT 1 FROM boards WHERE board_id = OLD.board_id)
BEGIN SELECT RAISE(ABORT, 'activity_log is append-only'); END;

-- 15. task_dependencies (FR-25, bonus): see db/migrations/001_fr25_task_dependencies.sql

-- 16. saved_views (FR-24, bonus) - a named filter/sort, private to one user on one board
CREATE TABLE saved_views (
    view_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER  NOT NULL REFERENCES users(user_id)   ON DELETE CASCADE,
    board_id      INTEGER  NOT NULL REFERENCES boards(board_id) ON DELETE CASCADE,
    name          TEXT     NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 40),
    query_string  TEXT     NOT NULL DEFAULT '',            -- e.g. q=bug&label=3&sort=due
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, board_id, name COLLATE NOCASE)        -- no duplicate names per user and board
);