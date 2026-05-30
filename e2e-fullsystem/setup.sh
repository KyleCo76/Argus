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
export ARTEMIS_PLUGINS_DIR="${REPO_ROOT}/plugins"
export ARTEMIS_PROJECT_DIR="${REPO_ROOT}"
export E2E_TMUX_SESSION="artemis-e2e"
# §A α env-lever: isolated tmux session for plain-spawn (tool_shim.issue_launch).
# preflight.sh ABORTs if this is unset/empty/"claude". NEVER set to "claude".
export ARTEMIS_SPAWN_TMUX_SESSION="artemis-e2e"
# Hermes seam — PM-Hermes supplies the driver + isolated server
export E2E_HERMES_URL="http://127.0.0.1:9888"
export E2E_HERMES_DRIVER=""  # set by PM-Hermes before stressors run

echo "[setup] Creating E2E directory tree..."
rm -rf "${E2E}" "${E2E_HOME}"
mkdir -p "${E2E}/data" "${E2E}/.artemis" "${E2E}/run" "${E2E}/logs"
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

# skip-keys (re-run#7 Fix): suppress the bypass-permissions warning dialog whose DEFAULT is
# "1. No, exit" — a bare Enter (issue_launch's double-Enter + the harness dismissal) selects
# EXIT and KILLS the child (re-run#7 panes died). The live ~/.claude/settings.json carries these
# (which is why fleet workers boot fine); the E2E must seed them too. With them set, the only
# remaining dialogs (folder-trust, MCP-approval) DEFAULT to safe ("Yes"/"Use") → bare Enter is safe.
cat > "${ARTEMIS_SETTINGS_PATH}" << SETTINGS
{
  "statusLine": {
    "command": "${SEEDED_STATUSLINE_CMD}"
  },
  "permissions": { "defaultMode": "bypassPermissions" },
  "skipDangerousModePermissionPrompt": true,
  "skipAutoPermissionPrompt": true
}
SETTINGS
echo "[setup] Wrote base settings.json (statusLine + bypass skip-keys) → ${ARTEMIS_SETTINGS_PATH}"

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
export ARTEMIS_PLUGINS_DIR="${ARTEMIS_PLUGINS_DIR}"
export ARTEMIS_PROJECT_DIR="${ARTEMIS_PROJECT_DIR}"
export E2E_TMUX_SESSION="${E2E_TMUX_SESSION}"
export ARTEMIS_SPAWN_TMUX_SESSION="${ARTEMIS_SPAWN_TMUX_SESSION}"
export E2E_HERMES_URL="${E2E_HERMES_URL}"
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
