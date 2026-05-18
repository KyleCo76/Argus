#!/usr/bin/env bash
# Argus hook script — POSTs a UserPromptSubmit event to the Argus daemon.
# Invoked by Claude Code on every UserPromptSubmit hook event.
# Env vars (set by CC at session launch):
#   ARGUS_SESSION_TOKEN  per-session auth token (X-Argus-Token)
#   ARGUS_DAEMON_URL     base URL of the daemon (default http://127.0.0.1:8765)
#
# Failure policy: silent. Argus observability MUST NOT break CC if the daemon
# is down or auth fails — `|| true` swallows all errors; stdout+stderr dropped.

set -u  # do NOT use -e; we want curl failure to fall through to the trailing `|| true`

ARGUS_DAEMON_URL="${ARGUS_DAEMON_URL:-http://127.0.0.1:8765}"
PANE_TTY="$(tty 2>/dev/null || echo unknown)"
OBSERVED_AT="$(date -u +'%Y-%m-%dT%H:%M:%SZ')"

curl -fsS \
  --max-time 2 \
  -X POST \
  -H "X-Argus-Token: ${ARGUS_SESSION_TOKEN:-}" \
  -H "Content-Type: application/json" \
  -d "{\"event_type\":\"UserPromptSubmit\",\"pane_tty\":\"${PANE_TTY}\",\"observed_at\":\"${OBSERVED_AT}\",\"payload\":{}}" \
  "${ARGUS_DAEMON_URL}/hooks/event" \
  > /dev/null 2>&1 || true
