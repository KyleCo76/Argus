-- migration: 0012_scheduled_messages
-- owner: phase-1-schema-w1
-- depends_on: [0001_core_initial]
--
-- Phase 1: scheduled_messages table for deferred/delayed message delivery.
-- status ∈ {pending, fired, cancelled}. Consumers: Phase 3-P writer, Phase 8.

CREATE TABLE scheduled_messages (
    schedule_id      TEXT PRIMARY KEY,
    sender           TEXT,
    recipient        TEXT,
    message          TEXT,
    fires_at_epoch   INTEGER,
    created_at       INTEGER,
    status           TEXT,
    CHECK (status IN ('pending', 'fired', 'cancelled'))
);

CREATE INDEX idx_scheduled_messages_fires_at
    ON scheduled_messages(fires_at_epoch)
    WHERE status = 'pending';
