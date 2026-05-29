-- migration: 0001_core_initial
-- owner: a1
-- depends_on: []

CREATE TABLE sessions (
    id              TEXT PRIMARY KEY,
    agent_id        TEXT NOT NULL,
    token_hash      TEXT NOT NULL UNIQUE,
    tmpfile_path    TEXT NOT NULL,
    launching_user  TEXT NOT NULL,
    created_at      INTEGER NOT NULL,
    closed_at       INTEGER,
    status          TEXT NOT NULL DEFAULT 'active',
    CHECK (status IN ('active', 'closed', 'crashed'))
);

CREATE INDEX idx_sessions_agent_active ON sessions(agent_id) WHERE status = 'active';

CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('core', 'plugin')),
    agent_id    TEXT,
    plugin_id   TEXT,
    event_type  TEXT NOT NULL,
    details     TEXT
);

CREATE INDEX idx_audit_log_ts ON audit_log(ts);
CREATE INDEX idx_audit_log_event_type ON audit_log(event_type);
CREATE INDEX idx_audit_log_source ON audit_log(source);

CREATE TABLE retention_buckets (
    object_type     TEXT NOT NULL,
    object_id       TEXT NOT NULL,
    bucket          TEXT NOT NULL,
    expires_at      INTEGER,
    PRIMARY KEY (object_type, object_id)
);

CREATE INDEX idx_retention_expires ON retention_buckets(expires_at) WHERE expires_at IS NOT NULL;
