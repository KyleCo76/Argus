-- migration: 0003_claimed_sessions
-- owner: b
-- depends_on: [0001_core_initial]

CREATE TABLE claimed_sessions (
    tmux_session_name    TEXT PRIMARY KEY,
    claim_type           TEXT NOT NULL CHECK (claim_type IN ('root', 'auto', 'manual')),
    claimed_at           INTEGER NOT NULL,
    released_at          INTEGER,
    claimed_by_agent_id  TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'released', 'vanished'))
);

CREATE INDEX idx_claimed_sessions_status
    ON claimed_sessions(status);

CREATE INDEX idx_claimed_sessions_claimed_by
    ON claimed_sessions(claimed_by_agent_id);

CREATE INDEX idx_claimed_sessions_claimed_at
    ON claimed_sessions(claimed_at DESC);
