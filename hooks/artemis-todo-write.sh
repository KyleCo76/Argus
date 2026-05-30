#!/usr/bin/env bash
# Artemis hook script — POSTs a TodoWrite event to the Artemis daemon.
# Invoked by Claude Code on every TodoWrite hook event.
# Env vars (set by CC at session launch):
#   ARTEMIS_SESSION_TOKEN  per-session auth token (X-Artemis-Token)
#   ARTEMIS_DAEMON_URL     base URL of the daemon (default http://127.0.0.1:8765)
#
# Failure policy: silent. Artemis observability MUST NOT break CC if the daemon
# is down or auth fails — `|| true` swallows all errors; stdout+stderr dropped.

set -u  # do NOT use -e; we want curl failure to fall through to the trailing `|| true`

ARTEMIS_DAEMON_URL="${ARTEMIS_DAEMON_URL:-http://127.0.0.1:8765}"
PANE_TTY="$(tty 2>/dev/null || echo unknown)"
OBSERVED_AT="$(date -u +'%Y-%m-%dT%H:%M:%SZ')"

curl -fsS \
  --max-time 2 \
  -X POST \
  -H "X-Artemis-Token: ${ARTEMIS_SESSION_TOKEN:-}" \
  -H "Content-Type: application/json" \
  -d "{\"event_type\":\"PostToolUse\",\"pane_tty\":\"${PANE_TTY}\",\"observed_at\":\"${OBSERVED_AT}\",\"payload\":{\"tool_name\":\"TodoWrite\"}}" \
  "${ARTEMIS_DAEMON_URL}/hooks/event" \
  > /dev/null 2>&1 || true
