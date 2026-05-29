-- migration: 0018_argus_exemptions
-- owner: phase7-resources-w1
-- depends_on: [0003_claimed_sessions]
--
-- Phase 7: born-correct argus_exemptions column on claimed_sessions.
-- Stores a JSON array of Sentinel role names for which this session is exempt
-- from monitoring (e.g. ["role1","role2"]).
-- V1-era planning used the name 'sentinel_exemptions'; that column never shipped,
-- so this is a born-correct add, not a rename. Logged to comms/rename-pending.md.

ALTER TABLE claimed_sessions ADD COLUMN argus_exemptions TEXT;
