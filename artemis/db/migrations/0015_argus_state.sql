-- migration: 0015_argus_state
-- owner: phase-1-schema-w1
-- depends_on: [0001_core_initial]
--
-- Phase 1: argus_state table — consolidated monitoring-core key-value state.
-- Composite PK (role, scope_key, state_key) supports multi-role state isolation.
-- Foundation-baseline rows: role='foundation', scope_key=<file path>,
-- state_key='sha256', state_value=<hash> (Phase 4 writes them).
-- Consumer: Phase 4 (foundation baselines), other monitoring consumers TBD.

CREATE TABLE argus_state (
    role         TEXT,
    scope_key    TEXT,
    state_key    TEXT,
    state_value  TEXT,
    updated_at   INTEGER,
    PRIMARY KEY (role, scope_key, state_key)
);
