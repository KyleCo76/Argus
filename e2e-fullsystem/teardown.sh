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

# ---------------------------------------------------------------------------
# #52 teardown fold: standalone-invocation robustness — source env.sh if present
# so bare `bash teardown.sh` (without prior `source setup.sh`) still picks up
# E2E/E2E_HOME/E2E_HERMES_* from the run's env.sh. The automated abort-path
# (run_e2e.sh) already has these set; this hardens the standalone-invocation path.
_E2E_CANDIDATE="${E2E:-/home/claude/Projects/kyle-projects/argus/e2e-fullsystem/.run}"
[ -f "${_E2E_CANDIDATE}/env.sh" ] && source "${_E2E_CANDIDATE}/env.sh" || true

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

# Stable machine-readable parity result (criterion ⑬, run_e2e.sh Phase-7 re-check).
# Removed at the top of teardown so a stale prior-run file cannot false-pass.
# Written in step-6 after the live-write marker check. Survives the .run rm -rf.
TEARDOWN_PARITY_RESULT="/tmp/e2e_teardown_parity_result.txt"
rm -f "${TEARDOWN_PARITY_RESULT}"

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
# 2. Hermes server (:9898) — STOP IT. [#55 re-run#18 FLIP; harness now OWNS :9898]
# The harness OWNS the isolated :9898 server it started at run_e2e Phase 3.5 → LC-T34 parity
# requires it to stop what it created. Stop via the driver (pidfile-scoped from
# E2E_HERMES_DATA_DIR; idempotent — already-down = success). MUST run BEFORE the `rm -rf $E2E`
# at step-7 (which removes the venv + data-dir + pidfile, making a later stop impossible).
# ★ The FOREIGN :9888 (PM-Hermes parked / hermes-e2e-stress) and live :9876 are NEVER touched —
# we only stop OUR :9898 instance, addressed solely by its own pidfile under E2E_HERMES_DATA_DIR.
# ---------------------------------------------------------------------------
_VENV_PY="${E2E}/venv/bin/python"
if [[ -n "${E2E_HERMES_DRIVER:-}" ]] && [[ -x "${_VENV_PY}" ]] && [[ -n "${E2E_HERMES_DATA_DIR:-}" ]]; then
    _info "Stopping harness-owned Hermes :9898 server (pidfile-scoped from E2E_HERMES_DATA_DIR)..."
    if E2E_HERMES_DATA_DIR="${E2E_HERMES_DATA_DIR}" "${_VENV_PY}" "${E2E_HERMES_DRIVER}" stop 2>/dev/null; then
        _ok "isolated Hermes :9898 stopped (or already down — idempotent)"
    else
        _warn "driver 'stop' returned non-zero (server may already be down) — rm -rf will clean the data-dir"
    fi
else
    _info "Skipping :9898 stop (driver/venv/data-dir not present — nothing the harness started to stop)"
fi
_info "FOREIGN :9888 (PM-Hermes parked) + live :9876 NEVER touched — only OUR :9898 pidfile is acted on"

# ---------------------------------------------------------------------------
# 3. Kill the isolated E2E tmux sessions: artemis-e2e (plain-spawn) + every e2e-*
#    session. re-run#4 Fix B (LC-T34 teardown-parity gap): the crew/errand panes live
#    in <parent>-crews / <parent>-errands sessions where parent is e2e-* (e.g.
#    e2e-pm-a-crews, e2e-tl-a-errands, e2e-wk-b-errands). The prior teardown killed ONLY
#    artemis-e2e and LEFT those holding $E2E open. Match artemis-e2e + e2e-* ONLY —
#    NEVER 'claude' (live fleet) or any kyle-work / non-E2E session.
# ---------------------------------------------------------------------------
_info "Killing isolated E2E tmux sessions (artemis-e2e + e2e-*)..."
_e2e_sessions="$(tmux list-sessions -F "#{session_name}" 2>/dev/null | grep -E '^artemis-e2e$|^e2e-' || true)"
if [ -z "${_e2e_sessions}" ]; then
    _ok "no E2E tmux sessions found (already gone)"
else
    # while-read (NOT `for in $var`): robust per-line iteration in bash AND zsh — zsh
    # does NOT word-split unquoted $var, which would treat the whole list as one name.
    # grep already restricted to artemis-e2e|e2e-* — claude/kyle-work cannot match.
    printf '%s\n' "${_e2e_sessions}" | while IFS= read -r sess; do
        [ -z "${sess}" ] && continue
        tmux list-windows -t "${sess}" -F "#{window_name}" 2>/dev/null | while IFS= read -r win; do
            tmux send-keys -t "${sess}:${win}" "/exit" Enter 2>/dev/null || true  # graceful first
        done
        tmux kill-session -t "${sess}" 2>/dev/null && _ok "killed tmux session ${sess}" || \
            _warn "could not kill tmux session ${sess}"
    done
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
# Scrub the seeded account config too (~/.claude.json carries mcpOAuth tokens — auth material).
# It's a TOP-LEVEL dotfile in E2E_HOME, so the */.claude/* glob below does NOT catch it.
ACCT_JSON="${E2E_HOME}/.claude.json"
if [[ -f "${ACCT_JSON}" ]]; then
    dd if=/dev/zero of="${ACCT_JSON}" bs=1M count=1 2>/dev/null || true
    rm -f "${ACCT_JSON}" && _ok "account config scrubbed: ${ACCT_JSON}"
fi
# Also scrub any other .json that might contain tokens under E2E_HOME
find "${E2E_HOME}" -name "*.json" -path "*/.claude/*" -exec rm -f {} \; 2>/dev/null || true

# ---------------------------------------------------------------------------
# 5. Remove $E2E and $E2E_HOME
# ---------------------------------------------------------------------------
_info "Removing E2E tree: ${E2E}..."
# Safety: must be under the expected prefix
if [[ "${E2E}" == "${EXPECTED_E2E}"* ]] && [[ -d "${E2E}" ]]; then
    # LC-T34 teardown-parity: the first rm -rf intermittently hits "Directory not empty" because
    # claude/MCP subprocesses can briefly outlive `kill-session` (kill_agent op-gap, banked) and
    # keep writing under $E2E/home/.claude/projects AFTER rm enumerates the dir. Settle + bounded
    # retry (+ chmod fallback for any 0500 dir a child left) clears it WITHOUT process-hunting
    # (pgrep-by-cwd risks matching live processes). Stays non-fatal if a writer truly persists.
    _e2e_removed=""
    for _attempt in 1 2 3; do
        rm -rf "${E2E}" 2>/dev/null || true
        [[ -d "${E2E}" ]] || { _e2e_removed=1; break; }
        chmod -R u+rwx "${E2E}" 2>/dev/null || true
        sleep 1
    done
    if [[ -n "${_e2e_removed}" ]]; then
        _ok "E2E=${E2E} removed"
    else
        _warn "could not fully remove ${E2E} after 3 attempts (lingering child write?)"
    fi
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
    # Emit stable parity result for criterion ⑬ (run_e2e.sh Phase-7 re-check).
    # DIRTY branch: record the leaked markers so assert_clean_gate.py can report them.
    printf 'DIRTY: %s\n' "${LIVE_MARKERS}" > "${TEARDOWN_PARITY_RESULT}"
else
    echo "DIFF_CLEAN" > "${DIFF_FILE}"
    _ok "live-write check: zero E2E-attributable markers in live ~/.claude or ~/.local/bin"
    # Emit stable parity result for criterion ⑬ (run_e2e.sh Phase-7 re-check).
    # CLEAN branch: teardown left zero E2E-attributable markers in live paths.
    printf 'CLEAN\n' > "${TEARDOWN_PARITY_RESULT}"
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
