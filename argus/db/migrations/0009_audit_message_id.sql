-- migration: 0009_audit_message_id
-- owner: ii7-lifespan-integration-w1 (W4)
-- depends_on: [0001_core_initial, 0007_audit_effective_sender, 0008_audit_hash_chain]
-- purpose: add message_id column to audit_log for daemon-assigned messages.id PK linkage (Bug #18 lineage per W1 §I.2.4).
-- pre-II.2-LAND: column EXISTS but populated NULL until II.2 W4 lifespan wires the messages.id source.

ALTER TABLE audit_log ADD COLUMN message_id INTEGER;
-- Pre-migration rows: NULL (no message_id linkage).
-- Post-II.2 (when messages table is in-process): populated from daemon-assigned messages.id at audit row write time.
-- CRITICAL: do NOT add FOREIGN KEY constraint pre-II.2 (messages table may not exist in same DB).
-- No CREATE INDEX in W4 II.7 scope; defer to II.2 W4 if query-pattern observed.
