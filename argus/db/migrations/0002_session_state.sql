-- migration: 0002_session_state
-- owner: b
-- depends_on: [0001_core_initial]

CREATE TABLE session_state_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id        TEXT NOT NULL,
    pane_tty        TEXT,
    event_type      TEXT NOT NULL CHECK (event_type IN ('state_diverged', 'hooks_drifted', 'session_stalled')),
    source          TEXT NOT NULL CHECK (source IN ('ps-t', 'hook', 'drift-scan', 'reconciliation')),
    payload         TEXT NOT NULL,
    observed_at     INTEGER NOT NULL,
    inserted_at     INTEGER NOT NULL
);

CREATE INDEX idx_session_state_events_agent_observed
    ON session_state_events(agent_id, observed_at DESC);

CREATE INDEX idx_session_state_events_event_type
    ON session_state_events(event_type);

CREATE INDEX idx_session_state_events_source
    ON session_state_events(source);
