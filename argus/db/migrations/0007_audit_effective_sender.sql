-- migration: 0007_audit_effective_sender
-- owner: ii7-effective-sender-wireup-w1 (W3)
-- depends_on: [0001_core_initial]
-- NOTE: brief expected 0002; migrations 0002-0006 pre-landed; renumbered to next-available 0007.

ALTER TABLE audit_log ADD COLUMN actor_role TEXT;
ALTER TABLE audit_log ADD COLUMN effective_sender TEXT;
ALTER TABLE audit_log ADD COLUMN final_effective_sender_at_recipient TEXT;
-- Existing rows: all 3 NULL (pre-II.7); legacy schema preserved.
-- agent_id column retains existing semantics (= actual_sender) for backward-compat.
