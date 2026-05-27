-- migration: 0017_budget_history
-- owner: phase-5-budget-w1
-- depends_on: [0001_core_initial]
--
-- Phase 5: budget_history table — 30-day rolling per-turn rate-limit snapshots.
-- Pruned daily via prune_budget_history() in housekeeping.
-- Consumers: budget ladder, plateau detector (Phase 5).
-- NULL fields expected during the first-response blind window.

CREATE TABLE budget_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at      INTEGER NOT NULL,   -- unix epoch seconds
    five_hour_pct    REAL,               -- NULL before first API response
    seven_day_pct    REAL,               -- NULL before first API response
    rate_limits_raw  TEXT                -- full JSON blob from rate-limits.json; nullable
);

CREATE INDEX budget_history_recorded_at ON budget_history(recorded_at);
