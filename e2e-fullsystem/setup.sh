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
# Hermes seam — ISOLATED :9898 server OWNED by this harness (#55 re-run#18 fold).
# E2E_HERMES_URL is the SINGLE routing knob: the driver derives --port (9898) from it, the
# daemon's HERMES_SERVER_URL is derived from it (run_e2e P3), preflight derives the port-isolation
# check from it. :9898 ≠ the FOREIGN :9888 (PM-Hermes parked E2E server) ≠ live :9876 (Hermes broker).
export E2E_HERMES_URL="http://127.0.0.1:9898"
export E2E_HERMES_DRIVER="/home/claude/Projects/claude-projects/hermes/e2e/e2e_hermes_driver.py"
export E2E_HERMES_DATA_DIR="${E2E}/hermes-data"  # isolated server data-dir: pidfile/log/store

# Broker-secret: DETERMINISTIC FILE-BASED provisioning (#55 re-run#18 prod-path validation).
# Drop the ambient-env crutch (HERMES_BROKER_SECRET exported into the daemon env → false-green).
# Export HERMES_CONFIG_DIR to an isolated dir under $E2E so the venv's `hermes ensure-broker-secret`
# mints/reads the E2E-isolated secret (NEVER live ~/.hermes/broker-secret).
# ★ VENV-ORDERING (re-run#18 restructure): ${E2E}/venv is created at Phase 2 (install_litmus),
# AFTER this setup.sh (Phase 1). So the MINT cannot run here (no venv-with-current-hermes yet) —
# it MOVED to run_e2e Phase 2.5 (after install). We only export HERMES_CONFIG_DIR here.
export HERMES_CONFIG_DIR="${E2E}/.hermes"

echo "[setup] Creating E2E directory tree..."
rm -rf "${E2E}" "${E2E_HOME}"
mkdir -p "${E2E}/data" "${E2E}/.artemis" "${E2E}/.artemis/state" "${E2E}/run" "${E2E}/logs"
mkdir -p "${E2E_HOME}/.claude" "${E2E_HOME}/.artemis" "${E2E_HOME}/.local/bin"
mkdir -p "${E2E}/hermes-data"                                  # isolated :9898 server data-dir
mkdir -p "${HERMES_CONFIG_DIR}" && chmod 700 "${HERMES_CONFIG_DIR}"  # CLI mints broker-secret here at P2.5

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
export E2E_HERMES_DRIVER="${E2E_HERMES_DRIVER}"
export E2E_HERMES_DATA_DIR="${E2E_HERMES_DATA_DIR}"
export HERMES_CONFIG_DIR="${HERMES_CONFIG_DIR}"
# NOTE: ARTEMIS_BROKER_SECRET_PATH is NOT captured here — it is minted at run_e2e Phase 2.5
# (after the venv+hermes-CLI exist) and lives in the run_e2e shell env for the P3 daemon. The
# P3 daemon launch passes it explicitly; teardown does not need it (it stops the :9898 server via
# E2E_HERMES_DATA_DIR pidfile, which IS captured above).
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
