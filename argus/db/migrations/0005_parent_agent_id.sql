-- migration: 0005_parent_agent_id
-- owner: e
-- depends_on: [0003_claimed_sessions, 0001_core_initial]
--
-- Phase E (Cross-Session Permissions): denormalize parent_agent_id per
-- claim row to feed RouterGate's ancestor walk + relationship resolver.
-- Backfill: NULL = root claim (treated as no-parent by W1 walk_ancestors).
-- INSERT-time population of this column is DEFERRED to fast-follow PR
-- (claim/manager.py:75 + claim-time CLI extension); v1 NULL-backfill is
-- acceptable per PM-Argus Option A decision.

ALTER TABLE claimed_sessions ADD COLUMN parent_agent_id TEXT;

CREATE INDEX idx_claimed_sessions_parent
    ON claimed_sessions(parent_agent_id) WHERE parent_agent_id IS NOT NULL;
