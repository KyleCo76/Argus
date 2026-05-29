-- migration: 0004_bash_exec
-- owner: c-w4
-- depends_on: [0001_core_initial]

-- Per-command tracking; populated by queue._dispatch and MCP run_command/cancel_command tools.
CREATE TABLE commands (
    cmd_id          TEXT PRIMARY KEY,                    -- UUID hex (32 chars)
    session_id      TEXT NOT NULL,                       -- references sessions.id (no FK; sessions may be removed but commands retained)
    command_text    TEXT NOT NULL,                       -- user-supplied command string
    exit_code       INTEGER,                             -- NULL until completion; NULL also if killed by signal
    pwd             TEXT,                                -- post-command PWD from state_echo
    env_hash        TEXT,                                -- post-command env hash from state_echo (64-char hex)
    truncated       INTEGER NOT NULL DEFAULT 0,          -- 1 if output exceeded 500 lines
    total_lines     INTEGER,                             -- full output line count
    submitted_at    REAL NOT NULL,                       -- time.monotonic() at enqueue
    completed_at    REAL,                                -- time.monotonic() at completion; NULL while in flight
    status          TEXT NOT NULL DEFAULT 'pending',     -- pending | running | completed | canceled | failed
    CHECK (status IN ('pending', 'running', 'completed', 'canceled', 'failed'))
);
CREATE INDEX idx_commands_session ON commands(session_id);
CREATE INDEX idx_commands_status ON commands(status) WHERE status != 'completed';

-- Background-process registry; populated by bg_procs.refresh_session.
-- (pid, start_time) is the PID-reuse-safe key per CR-C known risk #3.
CREATE TABLE background_procs (
    session_id      TEXT NOT NULL,                       -- references sessions.id (no FK; same rationale)
    pid             INTEGER NOT NULL,
    start_time      TEXT NOT NULL,                       -- opaque from ps -o lstart=; unique per process instance
    cmd_summary     TEXT NOT NULL,                       -- short args summary; max 120 chars
    discovered_at   REAL NOT NULL,                       -- time.monotonic() when first seen
    PRIMARY KEY (session_id, pid, start_time)
);
CREATE INDEX idx_bg_procs_session ON background_procs(session_id);
