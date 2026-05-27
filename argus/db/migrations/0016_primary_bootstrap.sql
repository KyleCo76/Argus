-- migration: 0016_primary_bootstrap
-- owner: phase-2-primary-w1
-- depends_on: [0011_sessions_primary]
--
-- Phase 2 Track D: primary bootstrap tokens + session role column.
--
-- primary_bootstrap_tokens: single-use 60s-TTL tokens that gate the first
-- primary designation. Rotation history retained (no deletion on consume).
-- Active token = row with consumed_at IS NULL.
-- sha256_hash UNIQUE prevents duplicate insertion across mints.
--
-- sessions.role: NULL = no special role; 'primary-aux' = primary-aux tier.
-- Primary designation is tracked via existing is_primary + primary_designated_at
-- columns (0011_sessions_primary); role='primary-aux' is distinct from is_primary.

ALTER TABLE sessions ADD COLUMN role TEXT NULL;

CREATE TABLE primary_bootstrap_tokens (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256_hash  TEXT NOT NULL UNIQUE,
    created_at   INTEGER NOT NULL,
    expires_at   INTEGER NOT NULL,
    consumed_at  INTEGER NULL,
    consumed_by  TEXT NULL
);
