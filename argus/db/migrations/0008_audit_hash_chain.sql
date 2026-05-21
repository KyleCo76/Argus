-- migration: 0008_audit_hash_chain
-- owner: ii7-effective-sender-wireup-w1 (W3)
-- depends_on: [0001_core_initial, 0007_audit_effective_sender]
-- NOTE: brief expected 0003; renumbered to 0008 (see 0007 note).

ALTER TABLE audit_log ADD COLUMN prev_row_hash TEXT;
ALTER TABLE audit_log ADD COLUMN row_hash TEXT;
-- Existing rows: both NULL (pre-chain); chain-break detection starts from first non-NULL row.
