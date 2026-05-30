#!/usr/bin/env bash
# teardown.sh — LC-T34 parity teardown (MANDATORY)
# Kill test daemon + test Hermes + all artemis-e2e children + tmux session.
# SCRUB seeded auth credentials (leave NO auth material).
# Remove $E2E + $E2E_HOME.
# diff-check ZERO writes to live ~/.claude, ~/.artemis, ~/.local/bin, ports 8765/9876.
#
# NEVER run against the live system. Only call with E2E/E2E_HOME set under a
# throwaway directory. This is safe to run repeatedly (idempotent).
set -uo pipefail  # NOT -e so cleanup continues past partial failures

E2E="${E2E:-}"
E2E_HOME="${E2E_HOME:-}"
TMUX_SESSION="${E2E_TMUX_SESSION:-artemis-e2e}"
DAEMON_PID_FILE="${E2E}/run/daemon.pid"
HERMES_PID_FILE="${E2E}/run/hermes.pid"
LOGS_DIR="${E2E}/logs"
# Teardown log lives in /tmp so it survives the rm -rf of $E2E
TEARDOWN_LOG="/tmp/artemis_e2e_teardown_$$.log"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

_info() { echo -e "${YELLOW}[teardown]${NC} $*" | tee -a "${TEARDOWN_LOG}" 2>/dev/null; true; }
_ok()   { echo -e "${GREEN}[teardown OK]${NC} $*" | tee -a "${TEARDOWN_LOG}" 2>/dev/null; true; }
_warn() { echo -e "${RED}[teardown WARN]${NC} $*" | tee -a "${TEARDOWN_LOG}" 2>/dev/null; true; }

# ---------------------------------------------------------------------------
# Sanity: require E2E to be set + NOT be a live ~ path
# ---------------------------------------------------------------------------
REAL_HOME="/home/claude"
if [[ -z "${E2E}" ]]; then
    echo "[teardown] ERROR: E2E not set — nothing to tear down" >&2
    exit 1
fi
# Guard: refuse to tear down live home
if [[ "${E2E}" == "${REAL_HOME}" ]] || [[ "${E2E_HOME}" == "${REAL_HOME}" ]]; then
    echo "[teardown] ABORT: E2E=${E2E} or E2E_HOME=${E2E_HOME} IS the live home — refusing" >&2
    exit 2
fi
# Guard: E2E must be under the repo .run dir
REPO_ROOT="/home/claude/Projects/kyle-projects/argus"
EXPECTED_E2E="${REPO_ROOT}/e2e-fullsystem/.run"
if [[ "${E2E}" != "${EXPECTED_E2E}"* ]]; then
    echo "[teardown] ABORT: E2E=${E2E} is not under ${EXPECTED_E2E} — refusing" >&2
    exit 2
fi

mkdir -p "${LOGS_DIR}" 2>/dev/null || true
_info "teardown starting at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
_info "E2E=${E2E}  E2E_HOME=${E2E_HOME}"

# ---------------------------------------------------------------------------
# 0. (F2, run#1 path-a) Live-write check = E2E-ATTRIBUTABLE MARKERS, NOT a full
#    ls-la diff of ~/.claude. The live fleet churns that dir every second
#    (session-env/shell-snapshots/projects/sessions/...), which FALSE-POSITIVED
#    run#1. We instead assert NO E2E-specific markers (.preflight_probe* / e2e-*)
#    leaked into live ~/.claude or ~/.local/bin. The TRUE isolation guarantee is
#    preflight's HOME-swap verification (asserts + probe-writes all under $E2E).
# ---------------------------------------------------------------------------
DIFF_FILE="/tmp/e2e_teardown_diff_$$_results.txt"

# ---------------------------------------------------------------------------
# 1. Kill test daemon (if running)
# ---------------------------------------------------------------------------
_info "Stopping test daemon..."
if [[ -f "${DAEMON_PID_FILE}" ]]; then
    DAEMON_PID=$(cat "${DAEMON_PID_FILE}" 2>/dev/null || echo "")
    if [[ -n "${DAEMON_PID}" ]]; then
        kill "${DAEMON_PID}" 2>/dev/null && _ok "daemon PID=${DAEMON_PID} killed" || \
            _warn "daemon PID=${DAEMON_PID} not found (may be already dead)"
    fi
    rm -f "${DAEMON_PID_FILE}"
fi
# Belt-and-suspenders: kill any remaining artemis daemon on port 8799
if command -v lsof >/dev/null 2>&1; then
    BOUND_PID=$(lsof -ti tcp:"${ARTEMIS_PORT:-8799}" 2>/dev/null | head -1)
    if [[ -n "${BOUND_PID}" ]]; then
        kill "${BOUND_PID}" 2>/dev/null && _ok "killed process on port ${ARTEMIS_PORT:-8799}" || true
    fi
fi

# ---------------------------------------------------------------------------
# 2. Hermes server (:9888) — DO NOT TOUCH. [F3, run#1 path-a / pm lifecycle call]
# PM-Hermes OWNS the Hermes server lifecycle: it starts :9888, runs the concurrent
# H-row stress, and tears it down itself. LC-T34 parity = THIS harness tears down
# ONLY what IT created (the 8799 daemon, $E2E tree, artemis-e2e tmux) — NEVER :9888.
# Killing it here would disrupt PM-Hermes's concurrent stress AND force a manual
# :9888 restart before every re-run (the run#1 incident).
# ---------------------------------------------------------------------------
_info "Leaving Hermes :9888 untouched (PM-Hermes owns its lifecycle)"

# ---------------------------------------------------------------------------
# 3. Kill all artemis-e2e tmux children
# ---------------------------------------------------------------------------
_info "Killing all artemis-e2e tmux windows..."
if tmux has-session -t "${TMUX_SESSION}" 2>/dev/null; then
    # List and kill all windows
    tmux list-windows -t "${TMUX_SESSION}" -F "#{window_name}" 2>/dev/null | while IFS= read -r win; do
        # Send graceful exit first
        tmux send-keys -t "${TMUX_SESSION}:${win}" "/exit" Enter 2>/dev/null || true
    done
    sleep 1
    # Kill the session outright
    tmux kill-session -t "${TMUX_SESSION}" 2>/dev/null && _ok "tmux session ${TMUX_SESSION} killed" || \
        _warn "could not kill tmux session ${TMUX_SESSION}"
else
    _ok "tmux session ${TMUX_SESSION} not found (already gone)"
fi

# ---------------------------------------------------------------------------
# 4. SCRUB seeded auth credentials (leave NO auth material)
# ---------------------------------------------------------------------------
_info "Scrubbing seeded auth credentials..."
CRED_FILE="${E2E_HOME}/.claude/.credentials.json"
if [[ -f "${CRED_FILE}" ]]; then
    # Overwrite with zeros before removing (belt-and-suspenders)
    dd if=/dev/zero of="${CRED_FILE}" bs=1 count="$(wc -c < "${CRED_FILE}" 2>/dev/null || echo 1024)" 2>/dev/null || true
    rm -f "${CRED_FILE}" && _ok "credentials scrubbed: ${CRED_FILE}"
else
    _ok "no credentials file at ${CRED_FILE} (already gone or never seeded)"
fi
# Also scrub any other .json that might contain tokens under E2E_HOME
find "${E2E_HOME}" -name "*.json" -path "*/.claude/*" -exec rm -f {} \; 2>/dev/null || true

# ---------------------------------------------------------------------------
# 5. Remove $E2E and $E2E_HOME
# ---------------------------------------------------------------------------
_info "Removing E2E tree: ${E2E}..."
# Safety: must be under the expected prefix
if [[ "${E2E}" == "${EXPECTED_E2E}"* ]] && [[ -d "${E2E}" ]]; then
    rm -rf "${E2E}" && _ok "E2E=${E2E} removed" || _warn "could not fully remove ${E2E}"
else
    _warn "E2E=${E2E} is not under ${EXPECTED_E2E} — skipping rm"
fi

# ---------------------------------------------------------------------------
# 6. (F2) Live-write check by E2E-ATTRIBUTABLE MARKERS (fleet-tolerant)
# ---------------------------------------------------------------------------
_info "Running live-system marker check (E2E-attributable artifacts only)..."

LIVE_WRITE_DETECTED=0

# ANY of these names in a live path = an E2E artifact that escaped isolation.
# The live fleet never writes .preflight_probe* or e2e-* names, so its constant
# churn (session-env/shell-snapshots/projects/...) does NOT trip this check.
LIVE_MARKERS=$(find "${REAL_HOME}/.claude" "${REAL_HOME}/.local/bin" -maxdepth 2 \
    \( -name '.preflight_probe*' -o -name 'e2e-*' -o -name '*e2e-fullsystem*' \) \
    2>/dev/null || true)
if [[ -n "${LIVE_MARKERS}" ]]; then
    LIVE_WRITE_DETECTED=1
    echo "LIVE_WRITE_DETECTED" > "${DIFF_FILE}"
    echo "${LIVE_MARKERS}" >> "${DIFF_FILE}"
    _warn "LIVE WRITE DETECTED — E2E markers escaped into live paths:"
    echo "${LIVE_MARKERS}" | head -20
else
    echo "DIFF_CLEAN" > "${DIFF_FILE}"
    _ok "live-write check: zero E2E-attributable markers in live ~/.claude or ~/.local/bin"
fi

# Also verify live ports are not in use by E2E processes
for port in 8765 9876; do
    if command -v lsof >/dev/null 2>&1; then
        live_proc=$(lsof -ti tcp:${port} 2>/dev/null || echo "")
        if [[ -n "${live_proc}" ]]; then
            _warn "Live port ${port} still bound (pid=${live_proc}) — check for E2E process leak"
            LIVE_WRITE_DETECTED=1
        fi
    fi
done

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo ""
if [[ "${LIVE_WRITE_DETECTED}" -ne 0 ]]; then
    echo -e "${RED}========================================${NC}" >&2
    echo -e "${RED}  TEARDOWN WARN: live-system write(s)   ${NC}" >&2
    echo -e "${RED}  detected — investigate diff file:      ${NC}" >&2
    echo -e "${RED}  ${DIFF_FILE}  ${NC}" >&2
    echo -e "${RED}========================================${NC}" >&2
    exit 1
fi

echo -e "${GREEN}================================================${NC}"
echo -e "${GREEN}  TEARDOWN COMPLETE — zero live-system writes  ${NC}"
echo -e "${GREEN}  Auth credentials scrubbed                     ${NC}"
echo -e "${GREEN}  E2E tree removed                              ${NC}"
echo -e "${GREEN}================================================${NC}"
exit 0
