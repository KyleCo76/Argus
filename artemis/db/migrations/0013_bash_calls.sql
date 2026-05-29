-- migration: 0013_bash_calls
-- owner: phase-1-schema-w1
-- depends_on: [0001_core_initial]
--
-- Phase 1: bash_calls table — per-call tracking for Phase 6 bash execution.
-- DISTINCT from legacy `commands` table (which uses monotonic REAL timestamps
-- and tracks exec-pane queue semantics). bash_calls tracks V3 atomic bash
-- executions with output-file offload. Consumer: Phase 6.

CREATE TABLE bash_calls (
    call_id              TEXT PRIMARY KEY,
    session_id           TEXT,
    command              TEXT,
    output_file_path     TEXT,
    exit_code            INTEGER,
    was_trimmed          INTEGER NOT NULL DEFAULT 0,
    original_size_chars  INTEGER,
    completed_at         INTEGER
);

CREATE INDEX idx_bash_calls_session ON bash_calls(session_id);
