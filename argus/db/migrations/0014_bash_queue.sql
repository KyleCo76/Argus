-- migration: 0014_bash_queue
-- owner: phase-1-schema-w1
-- depends_on: [0001_core_initial]
--
-- Phase 1: bash_queue table — per-session command queue for Phase 6 bash execution.
-- status ∈ {queued, running, completed, cancelled, errored}. Consumer: Phase 6.

CREATE TABLE bash_queue (
    queue_id          TEXT PRIMARY KEY,
    session_id        TEXT,
    command           TEXT,
    enqueued_at       INTEGER,
    started_at        INTEGER,
    status            TEXT,
    exit_code         INTEGER,
    output_file_path  TEXT,
    CHECK (status IN ('queued', 'running', 'completed', 'cancelled', 'errored'))
);

CREATE INDEX idx_bash_queue_session_status
    ON bash_queue(session_id, status);
