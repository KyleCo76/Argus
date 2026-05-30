#!/usr/bin/env bash
# preflight.sh — ISOLATION GUARD (the single most important safety script)
# Asserts ALL isolation env vars resolve UNDER $E2E/$E2E_HOME — never a live ~ path.
# Probe-writes a sentinel byte to each target ONLY AFTER all assertions pass (safe-only).
# ABORTS NON-ZERO if ANY target resolves to a live-~ path.
# MUST run before any artemis init / config write / install.
#
# Usage: source setup.sh && bash preflight.sh
# Returns: 0=PASS (isolated), non-zero=ABORT (live-~ contact detected)
set -uo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

_pass() { echo -e "${GREEN}[preflight PASS]${NC} $*"; }
_fail() { echo -e "${RED}[preflight ABORT]${NC} $*" >&2; }

ASSERT_FAIL=0  # isolation assertion failures
PROBE_FAIL=0   # probe-write failures (only run on safe paths)

# ---------------------------------------------------------------------------
# Required env vars — fail loudly if not set at all
# ---------------------------------------------------------------------------
for v in E2E E2E_HOME HOME ARTEMIS_PORT ARTEMIS_CONFIG_DIR ARTEMIS_DATA_DIR ARTEMIS_SETTINGS_PATH ARTEMIS_SPAWN_TMUX_SESSION; do
    if [[ -z "${!v:-}" ]]; then
        _fail "env var ${v} is not set — was setup.sh sourced?"
        ASSERT_FAIL=1
    fi
done
if [[ "${ASSERT_FAIL}" -ne 0 ]]; then
    exit 1
fi

# ---------------------------------------------------------------------------
# Core isolation check: every path must start with $E2E or $E2E_HOME
# ---------------------------------------------------------------------------
# Resolve real home for comparison (the un-swapped real user home)
REAL_HOME="$(getent passwd "${SUDO_USER:-${USER}}" | cut -d: -f6 2>/dev/null || echo "/home/claude")"

declare -A CHECKED_PATHS  # label → resolved path (only safe ones)

_assert_under_e2e() {
    local label="$1"
    local path="$2"
    local real_path
    real_path="$(realpath -m "${path}" 2>/dev/null || echo "${path}")"
    # ANCHORED prefixes (#55 decision-1 fold — SAME security class as the broker-secret assert):
    # trailing-slash prefixes so a sibling like "${E2E}-evil/..." cannot substring-bypass the
    # under-$E2E check. Genuine children "${E2E}/..." still match "${E2E%/}/"* (they ARE under it).
    local _e2e_pfx="${E2E%/}/" _ehome_pfx="${E2E_HOME%/}/" _home_pfx="${REAL_HOME%/}/"
    if [[ "${real_path}" == "${_home_pfx}"* ]] && \
       [[ "${real_path}" != "${_e2e_pfx}"* ]] && \
       [[ "${real_path}" != "${_ehome_pfx}"* ]]; then
        _fail "${label}=${path} resolves to LIVE ~ path (${real_path}) — ISOLATION BROKEN"
        ASSERT_FAIL=1
        return
    fi
    if [[ "${real_path}" != "${_e2e_pfx}"* ]] && [[ "${real_path}" != "${_ehome_pfx}"* ]]; then
        _fail "${label}=${path} resolves to ${real_path} — NOT under \$E2E or \$E2E_HOME"
        ASSERT_FAIL=1
        return
    fi
    _pass "${label}=${real_path} (under E2E)"
    CHECKED_PATHS["${label}"]="${real_path}"
}

_assert_under_e2e "HOME"                    "${HOME}"
_assert_under_e2e "ARTEMIS_CONFIG_DIR"      "${ARTEMIS_CONFIG_DIR}"
_assert_under_e2e "ARTEMIS_DATA_DIR"        "${ARTEMIS_DATA_DIR}"
_assert_under_e2e "ARTEMIS_SETTINGS_PATH"   "${ARTEMIS_SETTINGS_PATH}"

# Statusline wrapper target: derived from HOME (bare Path.home())
STATUSLINE_WRAPPER="${HOME}/.local/bin/artemis-statusline-wrapper.sh"
_assert_under_e2e "statusline_wrapper_target" "${STATUSLINE_WRAPPER}"

# ---------------------------------------------------------------------------
# ABORT NOW if any path failed isolation check
# (do NOT probe-write to potentially-live paths)
# ---------------------------------------------------------------------------
if [[ "${ASSERT_FAIL}" -ne 0 ]]; then
    echo ""
    echo -e "${RED}======================================${NC}" >&2
    echo -e "${RED}  PREFLIGHT ABORT — isolation broken  ${NC}" >&2
    echo -e "${RED}  Fix env vars before proceeding       ${NC}" >&2
    echo -e "${RED}======================================${NC}" >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Probe-write: ALL assertions passed — safe to probe-write to each target
# ---------------------------------------------------------------------------
_probe_write() {
    local label="$1"
    local target_path="$2"
    local sentinel="E2E_PREFLIGHT_SENTINEL_$$"

    local probe_dir
    probe_dir="$(dirname "${target_path}")"
    mkdir -p "${probe_dir}" 2>/dev/null || true
    local probe_file="${probe_dir}/.preflight_probe_${label}"

    echo "${sentinel}" > "${probe_file}" 2>/dev/null
    local read_back
    read_back="$(cat "${probe_file}" 2>/dev/null || echo "")"
    rm -f "${probe_file}" 2>/dev/null || true

    if [[ "${read_back}" == "${sentinel}" ]]; then
        _pass "probe-write ${label} → ${probe_dir} OK"
    else
        _fail "probe-write ${label} → ${probe_dir} FAILED (read_back=${read_back})"
        PROBE_FAIL=1
    fi
}

_probe_write "HOME"               "${HOME}/.probe"
_probe_write "CONFIG_DIR"         "${ARTEMIS_CONFIG_DIR}/probe"
_probe_write "DATA_DIR"           "${ARTEMIS_DATA_DIR}/probe"
_probe_write "SETTINGS_PATH"      "${ARTEMIS_SETTINGS_PATH}"
_probe_write "STATUSLINE_WRAPPER" "${STATUSLINE_WRAPPER}"

# ---------------------------------------------------------------------------
# Port isolation: confirm 8799 is NOT the live port
# ---------------------------------------------------------------------------
if [[ "${ARTEMIS_PORT}" == "8765" ]]; then
    _fail "ARTEMIS_PORT=8765 is the LIVE port — isolation broken"
    PROBE_FAIL=1
else
    _pass "ARTEMIS_PORT=${ARTEMIS_PORT} (not live 8765)"
fi

# ---------------------------------------------------------------------------
# Tmux session isolation: must NOT be the live 'claude' session
# ---------------------------------------------------------------------------
E2E_TMUX="${E2E_TMUX_SESSION:-artemis-e2e}"
if [[ "${E2E_TMUX}" == "claude" ]]; then
    _fail "E2E_TMUX_SESSION='claude' collides with the live session"
    PROBE_FAIL=1
else
    _pass "E2E_TMUX_SESSION=${E2E_TMUX} (not live 'claude')"
fi

# ---------------------------------------------------------------------------
# ARTEMIS_SPAWN_TMUX_SESSION: load-bearing ABORT guard (§A safety condition)
# Must be set to the E2E-isolated session. Default "claude" = LIVE session breach.
# Unset/empty → would fall through to prod default "claude" → INVIOLABLE ABORT.
# ---------------------------------------------------------------------------
_SPAWN_TMUX="${ARTEMIS_SPAWN_TMUX_SESSION:-}"
if [[ -z "${_SPAWN_TMUX}" ]]; then
    _fail "ARTEMIS_SPAWN_TMUX_SESSION is unset/empty — would default to 'claude' (LIVE session). Set ARTEMIS_SPAWN_TMUX_SESSION=artemis-e2e."
    PROBE_FAIL=1
elif [[ "${_SPAWN_TMUX}" == "claude" ]]; then
    _fail "ARTEMIS_SPAWN_TMUX_SESSION='claude' IS the live session — ISOLATION BROKEN. Set to 'artemis-e2e'."
    PROBE_FAIL=1
else
    _pass "ARTEMIS_SPAWN_TMUX_SESSION=${_SPAWN_TMUX} (not live 'claude'; plain-spawn target isolated)"
fi

# ---------------------------------------------------------------------------
# Phase-1.5: Hermes broker PORT isolation guard (#55 re-run#18 fold; FAIL-CLOSED).
# The harness now OWNS an ISOLATED :9898 Hermes server (single knob E2E_HERMES_URL). Assert the
# broker port is neither FOREIGN nor already-bound BEFORE the harness starts its own server (P3.5):
#   (a) port ∉ {9888, 9876} — 9888 = PM-Hermes parked E2E server; 9876 = live Hermes broker.
#       BOTH exclusions load-bearing: starting on either would collide with a foreign server.
#   (b) port not already bound — read-only bind-test; we NEVER connect/contact any server.
# NOTE: the broker-secret path / 0600 asserts MOVED to run_e2e Phase 2.5 (the secret isn't minted
# until after the venv+hermes-CLI exist at Phase 2; preflight runs at Phase 1.5, before that).
# ---------------------------------------------------------------------------
_BROKER_PORT="${E2E_HERMES_URL##*:}"   # http://127.0.0.1:9898 → 9898 (strip to last colon field)
if [[ -z "${E2E_HERMES_URL:-}" ]] || [[ -z "${_BROKER_PORT}" ]] || ! [[ "${_BROKER_PORT}" =~ ^[0-9]+$ ]]; then
    _fail "E2E_HERMES_URL unset or yields non-numeric broker port (E2E_HERMES_URL='${E2E_HERMES_URL:-}', port='${_BROKER_PORT}')."
    PROBE_FAIL=1
elif [[ "${_BROKER_PORT}" == "9888" ]] || [[ "${_BROKER_PORT}" == "9876" ]]; then
    _fail "broker port ${_BROKER_PORT} is FOREIGN (9888=PM-Hermes parked E2E server; 9876=live Hermes broker) — harness must NOT start its server there. Set E2E_HERMES_URL to an isolated port (:9898)."
    PROBE_FAIL=1
else
    # Read-only occupancy check (NO connect/contact): bind-test the port; success = free.
    if python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', ${_BROKER_PORT})); s.close()" 2>/dev/null; then
        _pass "Hermes broker port ${_BROKER_PORT} (∉ {9888,9876}, currently free — harness can start its isolated :${_BROKER_PORT} server)"
    else
        _fail "Hermes broker port ${_BROKER_PORT} is already BOUND (foreign occupant) — cannot start the isolated harness server there. Free the port or pick another."
        PROBE_FAIL=1
    fi
fi

# ---------------------------------------------------------------------------
# Final verdict
# ---------------------------------------------------------------------------
echo ""
if [[ "${PROBE_FAIL}" -ne 0 ]]; then
    echo -e "${RED}=========================================${NC}" >&2
    echo -e "${RED}  PREFLIGHT ABORT — probe-write failure  ${NC}" >&2
    echo -e "${RED}==========================================${NC}" >&2
    exit 1
fi

echo -e "${GREEN}============================================${NC}"
echo -e "${GREEN}  PREFLIGHT PASS — isolation verified OK   ${NC}"
echo -e "${GREEN}============================================${NC}"
exit 0
