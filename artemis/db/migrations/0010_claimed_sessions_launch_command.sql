-- migration: 0010_claimed_sessions_launch_command
-- owner: phase-1-schema-w1
-- depends_on: [0003_claimed_sessions]
--
-- Phase 1: add launch_command column to claimed_sessions.
-- Holds a JSON blob: {argv:[...], cwd, model, mcp_config, allowed_tools,
-- disallowed_tools, env_overrides}. Nullable; back-filled as sessions
-- re-register. Consumers: Phases 2/4/8 (launch-spec recovery).

ALTER TABLE claimed_sessions ADD COLUMN launch_command TEXT;
