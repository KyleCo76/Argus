#!/usr/bin/env bash
# setup.sh — Create E2E isolated environment + seed auth + base settings
# This script must be sourced (not executed) to export env vars to the caller,
# OR called via run_e2e.sh which handles the export context.
# Safe to run multiple times (idempotent — rm -rf + recreate).
set -euo pipefail

# ---------------------------------------------------------------------------
# Path constants (absolute — never relative)
# ---------------------------------------------------------------------------
REPO_ROOT="/home/claude/Projects/kyle-projects/argus"
E2E_ROOT="${REPO_ROOT}/e2e-fullsystem"
E2E="${E2E_ROOT}/.run"
E2E_HOME="${E2E}/home"

# ---------------------------------------------------------------------------
# Isolation env vars — the full set; also exported for child processes
# ---------------------------------------------------------------------------
export E2E="${E2E}"
export E2E_HOME="${E2E_HOME}"
export HOME="${E2E_HOME}"
export ARTEMIS_PORT="8799"
export ARTEMIS_DATA_DIR="${E2E}/data"
export ARTEMIS_CONFIG_DIR="${E2E}/.artemis"
export ARTEMIS_SETTINGS_PATH="${E2E_HOME}/.claude/settings.json"
# ARTEMIS_RATE_LIMITS_PATH (F-a, re-run#12 A-S5 fix): point the daemon's BudgetMonitor
# READ-path at a wrapper-FREE file under .run/.artemis/state (NOT the HOME-relative path
# the statusline wrapper writes) so A-S5's synthetic inject is not clobbered by the
# children's real rate-limits. Symmetric with ARTEMIS_SETTINGS_PATH.
export ARTEMIS_RATE_LIMITS_PATH="${ARTEMIS_CONFIG_DIR}/state/rate-limits-inject.json"
export ARTEMIS_PLUGINS_DIR="${REPO_ROOT}/plugins"
export ARTEMIS_PROJECT_DIR="${REPO_ROOT}"
export E2E_TMUX_SESSION="artemis-e2e"
# §A α env-lever: isolated tmux session for plain-spawn (tool_shim.issue_launch).
# preflight.sh ABORTs if this is unset/empty/"claude". NEVER set to "claude".
export ARTEMIS_SPAWN_TMUX_SESSION="artemis-e2e"
# Hermes seam — PM-Hermes supplies the driver + isolated server
export E2E_HERMES_URL="http://127.0.0.1:9888"
export E2E_HERMES_DRIVER=""  # set by PM-Hermes before stressors run

# HERMES_BROKER_SECRET: DETERMINISTIC provisioning (re-run#11 root-cause fix item 3). PM-Hermes
# writes its CURRENT :9888 broker-secret (EXPORT-FORM, 0600) to this PERSISTENT gitignored file at
# :9888-(re)start — persistent so it survives the .run teardown + a fresh invocation shell (NOT
# under ${E2E}, which is created-late + torn-down). We SOURCE it so the harness broker.register(:9888)
# authenticates (get_broker reads it env-only). If absent, the preflight FAIL-CLOSED guard aborts.
BROKER_SECRET_FILE="${E2E_ROOT}/.hermes-broker-secret"
if [[ -f "${BROKER_SECRET_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${BROKER_SECRET_FILE}"   # export-form: sets+exports HERMES_BROKER_SECRET (value never echoed)
    echo "[setup] Sourced HERMES_BROKER_SECRET from ${BROKER_SECRET_FILE} (preflight verifies non-empty)"
else
    echo "[setup] WARNING: ${BROKER_SECRET_FILE} absent — HERMES_BROKER_SECRET unset; preflight WILL ABORT (PM-Hermes must write its :9888 broker-secret there)"
fi

echo "[setup] Creating E2E directory tree..."
rm -rf "${E2E}" "${E2E_HOME}"
mkdir -p "${E2E}/data" "${E2E}/.artemis" "${E2E}/.artemis/state" "${E2E}/run" "${E2E}/logs"
mkdir -p "${E2E_HOME}/.claude" "${E2E_HOME}/.artemis" "${E2E_HOME}/.local/bin"

# ---------------------------------------------------------------------------
# Seed CC auth — copy real credentials into isolated home
# ---------------------------------------------------------------------------
REAL_CREDS="${REPO_ROOT}/../../../.claude/.credentials.json"
REAL_CREDS_ABS="/home/claude/.claude/.credentials.json"
if [[ -f "${REAL_CREDS_ABS}" ]]; then
    cp "${REAL_CREDS_ABS}" "${E2E_HOME}/.claude/.credentials.json"
    chmod 600 "${E2E_HOME}/.claude/.credentials.json"
    echo "[setup] Seeded CC credentials → ${E2E_HOME}/.claude/.credentials.json"
else
    echo "[setup] WARNING: no real credentials found at ${REAL_CREDS_ABS} — tests requiring CC auth will fail"
fi

# Seed CC account config (~/.claude.json) — REQUIRED for auth alongside .credentials.json
# (re-run#6 root cause): .credentials.json has the oauth TOKENS, but ~/.claude.json has the
# ACCOUNT (userID/oauthAccount/hasCompletedOnboarding). Without it the child runs FIRST-RUN
# onboarding → login/oauth-stuck → never connects. Top-level dotfile in HOME. Scrubbed at teardown.
REAL_CLAUDE_JSON="/home/claude/.claude.json"
if [[ -f "${REAL_CLAUDE_JSON}" ]]; then
    cp "${REAL_CLAUDE_JSON}" "${E2E_HOME}/.claude.json"
    chmod 600 "${E2E_HOME}/.claude.json"
    echo "[setup] Seeded CC account config → ${E2E_HOME}/.claude.json"
else
    echo "[setup] WARNING: no ~/.claude.json — children hit onboarding/login → will NOT connect"
fi

# ---------------------------------------------------------------------------
# Seed base settings.json with a CUSTOM statusLine.command
# (so Patch-C preserve-original is exercised during artemis init)
# ---------------------------------------------------------------------------
SEEDED_STATUSLINE_CMD="${E2E_HOME}/.claude/statusline-command.sh"
cat > "${SEEDED_STATUSLINE_CMD}" << 'SCRIPT'
#!/usr/bin/env sh
# seeded-custom-statusline — presence in settings.json exercises Patch-C preserve-original
echo "E2E-SEEDED-STATUSLINE-OK"
SCRIPT
chmod +x "${SEEDED_STATUSLINE_CMD}"

# HOME settings = fleet-parity for E2E spawned children (re-run#9/#10 config-parity audit, CEO nudge).
# - statusLine.type:"command" — REQUIRED by claude v2.1.158: a type-less statusLine raises a "Settings
#   Error" dialog that blocks boot (the live ~/.claude/settings.json carries type). augment_statusline
#   (Phase-2 artemis init) mutates ONLY .command, so it PRESERVES this type.
# - permissions.bypassPermissions + skip-keys (re-run#7): suppress the "Bypass Permissions mode" warning
#   whose DEFAULT is "1. No, exit" (a bare Enter KILLS the child). MUST be co-located in HOME; the
#   per-workdir bypass override is DROPPED in _fleet_plain_launch (re-run#9 finding).
# - suppression set (fleet-parity, behavior): autoCompact (a child auto-compacting mid-test = defect) +
#   promptSuggestion/awaySummary/inputNeededNotif/remoteControlAtStartup. NOT copied (isolation): the
#   live hooks (live argus paths; daemon injects its own), enabledPlugins (~45, slow/err boot), env (secrets).
cat > "${ARTEMIS_SETTINGS_PATH}" << SETTINGS
{
  "statusLine": {
    "type": "command",
    "command": "${SEEDED_STATUSLINE_CMD}"
  },
  "permissions": { "defaultMode": "bypassPermissions" },
  "skipDangerousModePermissionPrompt": true,
  "skipAutoPermissionPrompt": true,
  "autoCompactEnabled": false,
  "promptSuggestionEnabled": false,
  "awaySummaryEnabled": false,
  "inputNeededNotifEnabled": false,
  "remoteControlAtStartup": false
}
SETTINGS
echo "[setup] Wrote base settings.json (statusLine.type + bypass skip-keys + suppression set) → ${ARTEMIS_SETTINGS_PATH}"

# ---------------------------------------------------------------------------
# Write E2E env file (for re-sourcing in sub-shells / teardown)
# ---------------------------------------------------------------------------
cat > "${E2E}/env.sh" << ENVFILE
export E2E="${E2E}"
export E2E_HOME="${E2E_HOME}"
export HOME="${E2E_HOME}"
export ARTEMIS_PORT="${ARTEMIS_PORT}"
export ARTEMIS_DATA_DIR="${ARTEMIS_DATA_DIR}"
export ARTEMIS_CONFIG_DIR="${ARTEMIS_CONFIG_DIR}"
export ARTEMIS_SETTINGS_PATH="${ARTEMIS_SETTINGS_PATH}"
export ARTEMIS_RATE_LIMITS_PATH="${ARTEMIS_RATE_LIMITS_PATH}"
export ARTEMIS_PLUGINS_DIR="${ARTEMIS_PLUGINS_DIR}"
export ARTEMIS_PROJECT_DIR="${ARTEMIS_PROJECT_DIR}"
export E2E_TMUX_SESSION="${E2E_TMUX_SESSION}"
export ARTEMIS_SPAWN_TMUX_SESSION="${ARTEMIS_SPAWN_TMUX_SESSION}"
export E2E_HERMES_URL="${E2E_HERMES_URL}"
# HERMES_BROKER_SECRET: SOURCE the 0600 secret file (re-export for sub-shells/teardown without
# embedding the value in this 644 env.sh). Guarded so a missing file degrades to the preflight ABORT.
[ -f "${E2E_ROOT}/.hermes-broker-secret" ] && . "${E2E_ROOT}/.hermes-broker-secret"
ENVFILE
chmod 644 "${E2E}/env.sh"

# ---------------------------------------------------------------------------
# Write a before-fingerprint for teardown diff-check
# ---------------------------------------------------------------------------
{
    echo "# E2E isolation baseline fingerprint — $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    ls -la /home/claude/.claude/ 2>/dev/null || true
    ls -la /home/claude/.artemis/ 2>/dev/null || true
    ls -la /home/claude/.local/bin/ 2>/dev/null || true
} > "${E2E}/baseline_fingerprint.txt"

echo "[setup] Done. E2E=${E2E}  E2E_HOME=${E2E_HOME}"
