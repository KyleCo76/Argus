-- migration: 0006_lifecycle
-- owner: d
-- depends_on: [0001_core_initial, 0003_claimed_sessions]

-- ──────────────────────────────────────────────────────────────────────
-- (1) sessions table additions — Sub-TL-Stalled-Detection scope
-- ──────────────────────────────────────────────────────────────────────
-- Persists once-per-transition state-machine flag (Kyle Note #1).
-- Atomic UPDATE pattern: WHERE agent_id=:id AND stalled_flag=0; if
-- affected_rows=0 → already-stalled, no event emit. On transition out,
-- UPDATE SET stalled_flag=0, stalled_since=NULL.
ALTER TABLE sessions ADD COLUMN stalled_flag    INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sessions ADD COLUMN stalled_since   INTEGER NULL;

CREATE INDEX idx_sessions_stalled
    ON sessions(stalled_flag)
    WHERE stalled_flag = 1;

-- ──────────────────────────────────────────────────────────────────────
-- (2) primary_lock singleton — Sub-TL-Primary-Lock scope
-- ──────────────────────────────────────────────────────────────────────
-- Singleton row constraint via CHECK (id = 1) + INTEGER PRIMARY KEY.
-- last_heartbeat updated every 10s by primary; 30s TTL = 3 misses.
-- pane_tty captured at claim time for final-liveness `ps -t` check
-- before any auto-release.
CREATE TABLE primary_lock (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    primary_agent_id    TEXT NOT NULL,
    claimed_at          INTEGER NOT NULL,
    last_heartbeat      INTEGER NOT NULL,
    pane_tty            TEXT NULL
);

-- ──────────────────────────────────────────────────────────────────────
-- (3) break_glass_tokens — Sub-TL-Primary-Lock scope
-- ──────────────────────────────────────────────────────────────────────
-- Rotation history retained (no row deletion on rotate). Active token =
-- row with rotated_out_at IS NULL. Partial-unique-index enforces only
-- one active row at a time. sha256_hash UNIQUE prevents accidental
-- duplicate insertion across rotations.
CREATE TABLE break_glass_tokens (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256_hash     TEXT NOT NULL UNIQUE,
    created_at      INTEGER NOT NULL,
    rotated_out_at  INTEGER NULL
);

CREATE UNIQUE INDEX idx_break_glass_active
    ON break_glass_tokens(rotated_out_at)
    WHERE rotated_out_at IS NULL;
