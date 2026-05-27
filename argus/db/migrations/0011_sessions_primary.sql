-- migration: 0011_sessions_primary
-- owner: phase-1-schema-w1
-- depends_on: [0001_core_initial]
--
-- Phase 1: primary-session designation columns on sessions table.
-- is_primary=1 marks the designated primary; at most one row has is_primary=1
-- (enforced in Phase 2 logic, NOT a DB constraint).
-- primary_designated_at records when designation was last set; survives daemon restart.

ALTER TABLE sessions ADD COLUMN is_primary INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sessions ADD COLUMN primary_designated_at INTEGER;
