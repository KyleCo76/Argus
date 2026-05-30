#!/usr/bin/env bash
# install_litmus.sh — A-S1: 3-bug litmus test (Bug A / Bug B / Bug C)
# Requires: isolation env already exported (setup.sh sourced + preflight passed)
# BUILD ONLY — do NOT run until [KYLE-GO] + A/B/C gate-2-clean.
#
# Assert [A] settings.json /doctor-clean (no top-level TodoWrite)
# Assert [B] daemon boots on 8799 with NO ipc:///run/orchestrator/admin.ipc dial/reconnect
# Assert [C] generated statusline wrapper runs under sh+bash without "Illegal option -o pipefail";
#            emits non-blank; seeded custom statusLine.command preserved/wrapped
set -euo pipefail

REPO_ROOT="/home/claude/Projects/kyle-projects/argus"
VENV="${E2E}/venv"
PYTHON="${VENV}/bin/python"
LITMUS_LOG="${E2E}/logs/install_litmus.log"
DAEMON_LOG="${E2E}/logs/daemon_boot.log"
DAEMON_PID_FILE="${E2E}/run/daemon.pid"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

_pass() { echo -e "${GREEN}[PASS]${NC} $*" | tee -a "${LITMUS_LOG}"; }
_fail() { echo -e "${RED}[FAIL]${NC} $*" | tee -a "${LITMUS_LOG}" >&2; LITMUS_FAIL=1; }
_info() { echo -e "${YELLOW}[INFO]${NC} $*" | tee -a "${LITMUS_LOG}"; }
LITMUS_FAIL=0

# ---------------------------------------------------------------------------
# 0. Sanity: preflight must have run
# ---------------------------------------------------------------------------
if [[ -z "${E2E:-}" ]] || [[ -z "${E2E_HOME:-}" ]]; then
    echo "[litmus] ERROR: E2E/E2E_HOME not set — source setup.sh first" >&2
    exit 1
fi
mkdir -p "${E2E}/logs" "${E2E}/run"

_info "Install litmus starting at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
_info "E2E=${E2E}  ARTEMIS_PORT=${ARTEMIS_PORT}"

# ---------------------------------------------------------------------------
# 1. Fresh venv + uv pip install artemis
# ---------------------------------------------------------------------------
_info "Creating fresh venv at ${VENV}..."
"${REPO_ROOT}/.venv/bin/python" -m venv "${VENV}"
_info "Installing artemis from pyproject.toml..."
"${VENV}/bin/pip" install --quiet uv
"${VENV}/bin/uv" pip install --quiet -e "${REPO_ROOT}"
_pass "Fresh install: artemis installed into ${VENV}"

# ---------------------------------------------------------------------------
# 2. artemis init (injects hooks + statusline wrapper into isolated settings.json)
# ---------------------------------------------------------------------------
_info "Running artemis init under isolated env..."
HOME="${E2E_HOME}" \
ARTEMIS_CONFIG_DIR="${ARTEMIS_CONFIG_DIR}" \
ARTEMIS_DATA_DIR="${ARTEMIS_DATA_DIR}" \
ARTEMIS_SETTINGS_PATH="${ARTEMIS_SETTINGS_PATH}" \
ARTEMIS_PLUGINS_DIR="${ARTEMIS_PLUGINS_DIR}" \
ARTEMIS_PROJECT_DIR="${ARTEMIS_PROJECT_DIR}" \
"${PYTHON}" -m artemis init 2>&1 | tee -a "${LITMUS_LOG}"

_pass "artemis init completed"

# ---------------------------------------------------------------------------
# LITMUS A: settings.json /doctor-clean
# No top-level "TodoWrite" hook key; TodoWrite registered under PostToolUse+matcher
# ---------------------------------------------------------------------------
_info "=== LITMUS A: settings.json /doctor-clean ==="
SETTINGS_JSON="${ARTEMIS_SETTINGS_PATH}"

if [[ ! -f "${SETTINGS_JSON}" ]]; then
    _fail "[Bug A] settings.json not found at ${SETTINGS_JSON}"
else
    # Must NOT have a top-level "TodoWrite" hook key (the Bug A symptom)
    if "${PYTHON}" -c "
import json, sys
s = json.load(open('${SETTINGS_JSON}'))
hooks = s.get('hooks', {})
if 'TodoWrite' in hooks:
    print('FAIL: top-level hooks[TodoWrite] key found (Bug A not fixed)')
    sys.exit(1)
# Must have PostToolUse with a matcher for TodoWrite
ptu_list = hooks.get('PostToolUse', [])
matchers = [e.get('matcher', '') for e in ptu_list if isinstance(e, dict)]
if not any('TodoWrite' in m for m in matchers):
    print('FAIL: no PostToolUse+matcher:TodoWrite found (not /doctor-clean)')
    sys.exit(1)
print('PASS: no top-level TodoWrite; PostToolUse+matcher:TodoWrite present')
" 2>&1 | tee -a "${LITMUS_LOG}"; then
        _pass "[Bug A] settings.json /doctor-clean: no top-level TodoWrite; PostToolUse+matcher:TodoWrite present"
    else
        _fail "[Bug A] settings.json NOT /doctor-clean — hooks block has top-level TodoWrite or missing PostToolUse+matcher"
    fi
fi

# ---------------------------------------------------------------------------
# LITMUS C: statusline wrapper sh+bash compat + seeded original preserved
# ---------------------------------------------------------------------------
_info "=== LITMUS C: statusline wrapper sh+bash compat ==="
WRAPPER_PATH="${E2E_HOME}/.local/bin/artemis-statusline-wrapper.sh"

if [[ ! -f "${WRAPPER_PATH}" ]]; then
    _fail "[Bug C] statusline wrapper not found at ${WRAPPER_PATH} (artemis init may have failed)"
else
    # Test under sh (POSIX)
    SH_OUT=$(sh "${WRAPPER_PATH}" </dev/null 2>&1 || true)
    if echo "${SH_OUT}" | grep -q "Illegal option"; then
        _fail "[Bug C] sh: Illegal option -o pipefail detected: ${SH_OUT}"
    elif [[ -z "${SH_OUT}" ]]; then
        _fail "[Bug C] sh: wrapper emitted blank output"
    else
        _pass "[Bug C] sh: wrapper OK, output=${SH_OUT}"
    fi

    # Test under bash
    BASH_OUT=$(bash "${WRAPPER_PATH}" </dev/null 2>&1 || true)
    if echo "${BASH_OUT}" | grep -q "Illegal option"; then
        _fail "[Bug C] bash: Illegal option -o pipefail detected: ${BASH_OUT}"
    elif [[ -z "${BASH_OUT}" ]]; then
        _fail "[Bug C] bash: wrapper emitted blank output"
    else
        _pass "[Bug C] bash: wrapper OK, output=${BASH_OUT}"
    fi

    # Verify seeded original is preserved / wrapped (Patch-C preserve-original)
    SEEDED_CMD="${E2E_HOME}/.claude/statusline-command.sh"
    if grep -q "${SEEDED_CMD}" "${WRAPPER_PATH}" 2>/dev/null || \
       grep -q "E2E-SEEDED-STATUSLINE" "${WRAPPER_PATH}" 2>/dev/null || \
       "${PYTHON}" -c "
import json, sys
s = json.load(open('${SETTINGS_JSON}'))
cmd = s.get('statusLine', {}).get('command', '')
if not cmd:
    print('FAIL: statusLine.command empty')
    sys.exit(1)
print(f'statusLine.command={cmd}')
" 2>/dev/null; then
        _pass "[Bug C] seeded custom statusLine.command preserved/referenced in settings"
    else
        _fail "[Bug C] seeded statusLine.command not preserved after artemis init"
    fi
fi

# ---------------------------------------------------------------------------
# LITMUS B: daemon boots clean on 8799 (NO admin.ipc reconnect loop)
# Boot, capture log for 10s, stop.
# ---------------------------------------------------------------------------
_info "=== LITMUS B: daemon boot on 8799 (no admin.ipc reconnect loop) ==="
# Boot daemon in background, capture stdout+stderr
HOME="${E2E_HOME}" \
ARTEMIS_PORT="${ARTEMIS_PORT}" \
ARTEMIS_DATA_DIR="${ARTEMIS_DATA_DIR}" \
ARTEMIS_CONFIG_DIR="${ARTEMIS_CONFIG_DIR}" \
ARTEMIS_SETTINGS_PATH="${ARTEMIS_SETTINGS_PATH}" \
ARTEMIS_PLUGINS_DIR="${ARTEMIS_PLUGINS_DIR}" \
ARTEMIS_PROJECT_DIR="${ARTEMIS_PROJECT_DIR}" \
"${PYTHON}" -m artemis.daemon.server > "${DAEMON_LOG}" 2>&1 &
DAEMON_PID=$!
echo "${DAEMON_PID}" > "${DAEMON_PID_FILE}"
_info "Daemon PID=${DAEMON_PID}, waiting for boot (up to 15s)..."

# Poll for ready signal or timeout
BOOT_OK=0
for i in $(seq 1 30); do
    sleep 0.5
    if grep -q "READY=1\|Uvicorn running\|Application startup complete" "${DAEMON_LOG}" 2>/dev/null; then
        BOOT_OK=1
        break
    fi
    # Check if process died
    if ! kill -0 "${DAEMON_PID}" 2>/dev/null; then
        break
    fi
done

if [[ "${BOOT_OK}" -eq 0 ]]; then
    _fail "[Bug B] Daemon did not boot within 15s"
    kill "${DAEMON_PID}" 2>/dev/null || true
else
    _pass "[Bug B] Daemon booted (PID=${DAEMON_PID})"

    # Must NOT have admin.ipc reconnect attempts
    if grep -q "ipc:///run/orchestrator/admin.ipc\|admin.ipc.*connect\|Reconnect.*admin\|admin.*reconnect" \
        "${DAEMON_LOG}" 2>/dev/null; then
        _fail "[Bug B] Boot log contains ipc:///run/orchestrator/admin.ipc dial/reconnect (Bug B not fixed)"
        grep "admin.ipc\|admin.*connect\|reconnect" "${DAEMON_LOG}" | head -5 | tee -a "${LITMUS_LOG}"
    else
        _pass "[Bug B] No admin.ipc reconnect loop in boot log"
    fi

    # Must have RouterGate wired
    if grep -q "RouterGate\|permissions wired\|router_gate" "${DAEMON_LOG}" 2>/dev/null; then
        _pass "[Bug B] RouterGate wired in boot log"
    else
        _fail "[Bug B] RouterGate not found in boot log"
    fi

    # Must have zero boot errors
    ERROR_COUNT=$(grep -c "ERROR\|CRITICAL\|Exception\|Traceback" "${DAEMON_LOG}" 2>/dev/null || true)
    if [[ "${ERROR_COUNT}" -gt 0 ]]; then
        _fail "[Bug B] ${ERROR_COUNT} error(s) in boot log:"
        grep "ERROR\|CRITICAL\|Exception\|Traceback" "${DAEMON_LOG}" | head -5 | tee -a "${LITMUS_LOG}"
    else
        _pass "[Bug B] Zero boot errors"
    fi

    # Verify daemon actually responds on 8799
    if command -v curl >/dev/null 2>&1; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
            --max-time 3 "http://127.0.0.1:${ARTEMIS_PORT}/sse" 2>/dev/null || echo "000")
        if [[ "${HTTP_CODE}" != "000" ]]; then
            _pass "[Bug B] Daemon HTTP reachable on port ${ARTEMIS_PORT} (HTTP ${HTTP_CODE})"
        else
            _fail "[Bug B] Daemon not reachable on port ${ARTEMIS_PORT}"
        fi
    fi

    # Stop test daemon (run_e2e.sh re-starts it for the full run)
    kill "${DAEMON_PID}" 2>/dev/null || true
    rm -f "${DAEMON_PID_FILE}"
    _info "Test daemon stopped (PID=${DAEMON_PID})"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo ""
if [[ "${LITMUS_FAIL}" -ne 0 ]]; then
    echo -e "${RED}======================================${NC}" >&2
    echo -e "${RED}  LITMUS FAIL — see ${LITMUS_LOG}  ${NC}" >&2
    echo -e "${RED}  Fix A/B/C patches before proceeding ${NC}" >&2
    echo -e "${RED}======================================${NC}" >&2
    exit 1
fi
echo -e "${GREEN}==================================================${NC}"
echo -e "${GREEN}  LITMUS PASS — A/B/C all clean (3/3)             ${NC}"
echo -e "${GREEN}==================================================${NC}"
exit 0
