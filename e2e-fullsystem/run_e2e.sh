#!/usr/bin/env bash
# run_e2e.sh — Top-level E2E orchestrator for Artemis V3 full-system test.
# DO NOT RUN until [KYLE-GO]: A/B/C gate-2-clean + harness gate-2-clean + CEO/Kyle go.
#
# Execution phases:
#   1. setup        → create E2E env + seed auth + export isolation
#   1.5 preflight   → ABORT on red (live-~ contact) — FAIL-CLOSED gate
#   2. install_litmus → 3-bug litmus (A/B/C); STOP on failure
#   3. daemon-up    → start V3 daemon on 8799 (isolated)
#   4. spawn_taxonomy → launch 11 sessions + verify
#   5. stressors    → A-S3..S8, S12; Hermes via seam
#   6. assert       → evaluate 16 criteria (incl. ⑯ path-1 negative-assert)
#   7. teardown     → scrub auth + remove E2E tree + diff-check
#
# FAIL-CLOSED: if preflight ABORTS, script exits before any install/write.
set -uo pipefail

REPO_ROOT="/home/claude/Projects/kyle-projects/argus"
E2E_DIR="${REPO_ROOT}/e2e-fullsystem"
E2E="${E2E_DIR}/.run"
E2E_HOME="${E2E}/home"
VENV_PYTHON="${E2E}/venv/bin/python"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

_step()  { echo -e "\n${GREEN}=== $* ===${NC}"; }
_info()  { echo -e "${YELLOW}[run_e2e]${NC} $*"; }
_fail()  { echo -e "${RED}[run_e2e FAIL]${NC} $*" >&2; }

E2E_FAIL=0
START_TIME=$(date +%s)

trap_teardown() {
    local exit_code=$?
    if [[ "${exit_code}" -ne 0 ]]; then
        _fail "E2E failed with exit code ${exit_code} — running teardown"
        # LOG-PRESERVE (run#3 bug): teardown's rm -rf $E2E destroys $E2E/logs — copy them OUT
        # FIRST so a FAILING run is diagnosable (run#3's spawn failure was un-recoverable post-hoc).
        if [[ -n "${E2E:-}" ]] && [[ -d "${E2E}/logs" ]]; then
            _preserved="/tmp/e2e-run-logs-$(date +%Y%m%d-%H%M%S)-$$"
            if cp -r "${E2E}/logs" "${_preserved}" 2>/dev/null; then
                _info "Preserved run logs (pre-teardown) -> ${_preserved}"
            else
                _info "Log-preserve attempt failed (non-fatal)"
            fi
        fi
    fi
    # Always run teardown to avoid leftover state
    if [[ -f "${E2E_DIR}/teardown.sh" ]]; then
        bash "${E2E_DIR}/teardown.sh" || true
    fi
}
trap trap_teardown EXIT

# ---------------------------------------------------------------------------
# Phase 1: setup
# ---------------------------------------------------------------------------
_step "Phase 1: setup"
source "${E2E_DIR}/setup.sh"

# ---------------------------------------------------------------------------
# Phase 1.5: preflight — ABORT on red (FAIL-CLOSED)
# ---------------------------------------------------------------------------
_step "Phase 1.5: preflight (FAIL-CLOSED isolation guard)"
if ! bash "${E2E_DIR}/preflight.sh"; then
    _fail "PREFLIGHT ABORT — isolation not verified. Halting before any install/write."
    exit 1
fi
_info "Preflight PASS — proceeding."

# ---------------------------------------------------------------------------
# Phase 2: install + litmus (3-bug check A/B/C)
# ---------------------------------------------------------------------------
_step "Phase 2: install_litmus (A/B/C)"
if ! bash "${E2E_DIR}/install_litmus.sh"; then
    _fail "Litmus FAIL — A/B/C not all clean. Fix patches before proceeding."
    exit 1
fi

# ---------------------------------------------------------------------------
# Phase 2.5: broker-secret MINT (#55 re-run#18; VENV-ORDERING fold).
# ---------------------------------------------------------------------------
# The MINT moved here from setup.sh: ${E2E}/venv (with the CURRENT hermes CLI) is created at
# Phase 2 (install_litmus), so only NOW can `hermes ensure-broker-secret` run. We mint with the
# VENV's hermes binary (not any PATH hermes) → guarantees the #55 subcommands exist.
# Secret value NEVER printed — only its PATH + sha256-bound 0600 mode are surfaced.
_step "Phase 2.5: broker-secret mint (venv hermes CLI)"
VENV_HERMES="$(dirname "${VENV_PYTHON}")/hermes"
if [[ ! -x "${VENV_HERMES}" ]]; then
    _fail "venv hermes CLI not found at ${VENV_HERMES} — install_litmus co-install must have failed."
    exit 1
fi
# Mint-if-absent + print path (idempotent). HERMES_CONFIG_DIR scopes it under ${E2E}/.hermes.
_BSP="$(HERMES_CONFIG_DIR="${E2E}/.hermes" "${VENV_HERMES}" ensure-broker-secret)" || {
    _fail "'hermes ensure-broker-secret' FAILED — cannot provision broker-secret. Aborting."
    exit 1
}
if [[ -z "${_BSP}" ]]; then
    _fail "'hermes ensure-broker-secret' printed no path — cannot provision broker-secret. Aborting."
    exit 1
fi
export ARTEMIS_BROKER_SECRET_PATH="${_BSP}"

# Secret-path-under-$E2E assert (MOVED from preflight; ANCHORED-prefix style — sibling
# "${E2E}-evil" cannot substring-bypass). FAIL-CLOSED: abort if not a genuine child of ${E2E}/.
_BSP_REAL="$(realpath -m "${ARTEMIS_BROKER_SECRET_PATH}" 2>/dev/null || echo "${ARTEMIS_BROKER_SECRET_PATH}")"
_E2E_PREFIX="${E2E%/}/"
if [[ "${_BSP_REAL}" != "${_E2E_PREFIX}"* ]]; then
    _fail "ARTEMIS_BROKER_SECRET_PATH=${ARTEMIS_BROKER_SECRET_PATH} (resolved ${_BSP_REAL}) is NOT under \${E2E}/ — ISOLATION BROKEN. Aborting."
    exit 1
fi
if [[ ! -f "${_BSP_REAL}" ]]; then
    _fail "broker-secret file ${_BSP_REAL} does not exist after mint — aborting."
    exit 1
fi
# 0600 secret-hygiene assert (MOVED from preflight). Hermes mints 0600; harness gates it visibly.
_BSP_MODE="$(stat -c '%a' "${_BSP_REAL}" 2>/dev/null)"
if [[ "${_BSP_MODE}" != "600" ]]; then
    _fail "broker-secret file ${_BSP_REAL} mode=${_BSP_MODE} — expected 0600 (Hermes mint should write 0600). Aborting."
    exit 1
fi
_info "broker-secret minted under E2E (mode 0600): ${_BSP_REAL}"
# #55 CEO bar item 1: VISIBLE positive prod-path line (ambient inject DROPPED, file-source ON).
echo "[run_e2e] #55 PROD-PATH: HERMES_BROKER_SECRET ambient inject DROPPED — daemon SOURCES broker-secret from file (ARTEMIS_BROKER_SECRET_PATH=${ARTEMIS_BROKER_SECRET_PATH})"

# ---------------------------------------------------------------------------
# Phase 3: daemon-up on 8799
# ---------------------------------------------------------------------------
_step "Phase 3: daemon-up on port 8799"
_info "Starting V3 daemon on port ${ARTEMIS_PORT:-8799}..."
# Boot-blocker env (run#2 path-a, same class as litmus-B): a non-root daemon needs the
# control-socket template + HMAC-key redirected to writable $E2E paths, else it crashes at
# plugin-socket makedirs('/run/artemis'). run#1 fixed install_litmus's litmus-B boot; THIS is
# the SEPARATE Phase-3 governing-daemon boot — same fix needed (2nd of 2 daemon-boot sites).
mkdir -p "${E2E}/run/sock" "${E2E}/.artemis"
HOME="${E2E_HOME}" \
ARTEMIS_PORT="${ARTEMIS_PORT:-8799}" \
ARTEMIS_DATA_DIR="${ARTEMIS_DATA_DIR}" \
ARTEMIS_CONFIG_DIR="${ARTEMIS_CONFIG_DIR}" \
ARTEMIS_SETTINGS_PATH="${ARTEMIS_SETTINGS_PATH}" \
ARTEMIS_RATE_LIMITS_PATH="${ARTEMIS_RATE_LIMITS_PATH}" \
ARTEMIS_PLUGINS_DIR="${ARTEMIS_PLUGINS_DIR}" \
ARTEMIS_PROJECT_DIR="${ARTEMIS_PROJECT_DIR}" \
ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE="${E2E}/run/sock/{plugin_name}/control.sock" \
ARTEMIS_HMAC_KEY_PATH="${E2E}/.artemis/hmac.key" \
HERMES_CONFIG_DIR="${HERMES_CONFIG_DIR:-${E2E}/.hermes}" \
ARTEMIS_BROKER_SECRET_PATH="${ARTEMIS_BROKER_SECRET_PATH:-}" \
HERMES_SERVER_URL="${E2E_HERMES_URL}/mcp" \
"${VENV_PYTHON}" -m artemis.daemon.server \
    > "${E2E}/logs/daemon_run.log" 2>&1 &
DAEMON_PID=$!
echo "${DAEMON_PID}" > "${E2E}/run/daemon.pid"

# Wait for daemon ready (up to 15s)
DAEMON_READY=0
for i in $(seq 1 30); do
    sleep 0.5
    if grep -q "READY=1\|Uvicorn running\|Application startup complete" \
        "${E2E}/logs/daemon_run.log" 2>/dev/null; then
        DAEMON_READY=1
        break
    fi
    if ! kill -0 "${DAEMON_PID}" 2>/dev/null; then
        break
    fi
done

if [[ "${DAEMON_READY}" -eq 0 ]]; then
    _fail "Daemon failed to boot on port ${ARTEMIS_PORT:-8799}"
    exit 1
fi
_info "Daemon running (PID=${DAEMON_PID})"

# #55 CEO bar item 1 — EARLY informational arming check. The daemon's broker-secret FILE-LOADER
# (tool_shim._load_broker_secret, _log.info "broker-secret loaded from <path> (sha256-prefix=...)")
# fires on the daemon's FIRST get_broker() call (internal-signals send_message), which happens
# during the stressors (Phase 5), NOT at boot-ready. So at this point the line is normally absent.
# This is an INFORMATIONAL "armed" line only; the AUTHORITATIVE positive CONFIRM is the late grep
# after Phase 5 (search for "#55 late CONFIRM"). Path + sha256-prefix only; never the value.
if grep -q "broker-secret loaded from" "${E2E}/logs/daemon_run.log" 2>/dev/null; then
    echo "[run_e2e] #55 PROD broker-secret loader already CONFIRMED in daemon: $(grep -m1 "broker-secret loaded from" "${E2E}/logs/daemon_run.log")"
else
    echo "[run_e2e] broker-secret prod-path armed (file-source ON, ambient DROPPED; loader fires on first daemon broker use → authoritative CONFIRM after Phase 5)."
fi

# ---------------------------------------------------------------------------
# Phase 3.5: start ISOLATED Hermes :9898 server (#55 re-run#18 fold; harness-OWNED).
# ---------------------------------------------------------------------------
# The harness now OWNS the :9898 server (≠ FOREIGN :9888 PM-Hermes parked / ≠ live :9876). The
# driver derives --port 9898 from E2E_HERMES_URL + reads the broker-secret read-once (minted at
# Phase 2.5). It MUST be up before Phase-4 spawn (children broker.register to :9898) + Phase-5
# stressors. Run under the venv python so the current hermes server module is importable.
_step "Phase 3.5: start isolated Hermes server (:9898)"
if ! E2E_HERMES_URL="${E2E_HERMES_URL}" \
     HERMES_CONFIG_DIR="${E2E}/.hermes" \
     E2E_HERMES_DATA_DIR="${E2E_HERMES_DATA_DIR}" \
     "${VENV_PYTHON}" "${E2E_HERMES_DRIVER}" start; then
    _fail "Isolated Hermes :9898 server failed to start (driver 'start' returned non-zero). Aborting."
    exit 1
fi
_info "Isolated Hermes server up on ${E2E_HERMES_URL} (harness-owned; teardown stops it via pidfile)."

# ---------------------------------------------------------------------------
# Phase 4: spawn_taxonomy (requires KYLE-GO — 11 CC sessions)
# ---------------------------------------------------------------------------
_step "Phase 4: spawn_taxonomy (~11 sessions)"
if ! HOME="${E2E_HOME}" "${VENV_PYTHON}" "${E2E_DIR}/spawn_taxonomy.py"; then
    _fail "spawn_taxonomy FAIL"
    E2E_FAIL=1
fi
# FAIL-FAST (run#3 bug): the stressors + clean-gate REQUIRE the spawned hierarchy; running them
# after a spawn FAIL is vacuous (run#3 ran Phase-5 on zero spawned sessions). Abort now — the EXIT
# trap preserves logs + tears down.
if [[ "${E2E_FAIL}" -ne 0 ]]; then
    _fail "Phase-4 spawn FAILED — aborting before stressors/gate (FAIL-FAST)."
    exit 1
fi

# ---------------------------------------------------------------------------
# Phase 4.5: PM-Hermes stress WINDOW-OPEN signal (children alive on :9898)
# ---------------------------------------------------------------------------
# Phase-4 succeeded → the spawned hierarchy is live (children on :9898, daemon
# :8799 up, e2e-wk-a = the H-S5/S6 disconnect/reconnect target). Clear any stale
# sentinel from a prior aborted run (else the Phase-5.5 barrier would false-release),
# then emit a distinct marker so the run-coord (pm-artemis) signals PM-Hermes GO to
# run the H-stressors CONCURRENTLY with the A-row stressors below. The Phase-5.5
# barrier waits for PM-Hermes's done-sentinel before the Phase-6 gate.
HERMES_SENTINEL="${E2E}/.hermes_stress_done"
rm -f "${HERMES_SENTINEL}"
echo -e "${GREEN}★ PM-HERMES STRESS WINDOW OPEN${NC} — children alive on :9898; daemon :8799 up; e2e-wk-a = H-S5/S6 target"

# ---------------------------------------------------------------------------
# Phase 5: stressors
# ---------------------------------------------------------------------------
_step "Phase 5: stressors"
STRESSOR_FAIL=0
STRESSOR_SKIP_COUNT=0
STRESSOR_SKIP_NAMES=""

run_stressor() {
    local name="$1"
    local script="$2"
    _info "Running stressor: ${name}"
    local exit_code=0
    HOME="${E2E_HOME}" "${VENV_PYTHON}" "${script}" || exit_code=$?
    if [[ "${exit_code}" -eq 2 ]]; then
        # Exit code 2 = SKIP (flagged) — not a pass, not a fail; carries to summary.
        # SKIP must NOT read as PASS (CEO §13 gate-arithmetic check).
        _info "SKIPPED (flagged): ${name} — carry to summary as SKIP, not PASS"
        STRESSOR_SKIP_COUNT=$(( STRESSOR_SKIP_COUNT + 1 ))
        STRESSOR_SKIP_NAMES="${STRESSOR_SKIP_NAMES} ${name}"
    elif [[ "${exit_code}" -ne 0 ]]; then
        _fail "Stressor FAIL: ${name}"
        STRESSOR_FAIL=1
    fi
}

run_stressor "A-S3 drift-detection-observability" "${E2E_DIR}/stressors/a_s3_hooks_fire_e2e.py"
run_stressor "A-S4 RouterGate-ACL"    "${E2E_DIR}/stressors/a_s4_routergate_acl.py"
run_stressor "A-S5 budget-ladder"     "${E2E_DIR}/stressors/a_s5_budget_ladder.py"
run_stressor "A-S6 supervisor-restart-backoff" "${E2E_DIR}/stressors/a_s6_supervisor_crash.py"
run_stressor "A-S7 lifecycle"         "${E2E_DIR}/stressors/a_s7_lifecycle.py"
run_stressor "A-S8 audit-log"         "${E2E_DIR}/stressors/a_s8_audit_log.py"
run_stressor "A-S12 mcp-resources"    "${E2E_DIR}/stressors/a_s12_mcp_resources.py"

# Report skip summary (SKIP ≠ PASS — CEO §13 gate-arithmetic: N−1 PASS + 1 SKIP)
if [[ "${STRESSOR_SKIP_COUNT}" -gt 0 ]]; then
    _info "Stressors skipped (flagged, not counted as PASS):${STRESSOR_SKIP_NAMES}"
fi

if [[ "${STRESSOR_FAIL}" -ne 0 ]]; then
    _fail "One or more stressors FAILED"
    E2E_FAIL=1
fi
# FAIL-FAST: a non-clean run is not cutover-ready; abort before the clean-gate (the gate asserts a
# CLEAN run). Preserved logs + stressor output carry the diagnostics.
if [[ "${E2E_FAIL}" -ne 0 ]]; then
    _fail "Phase-5 stressors FAILED — aborting before clean-gate (FAIL-FAST)."
    exit 1
fi

# ---------------------------------------------------------------------------
# Phase 5.5: PM-Hermes H-stress BARRIER (FAIL-FAST, non-vacuous, bounded)
# ---------------------------------------------------------------------------
# Criteria ⑥⑦⑨ read audit_log rows that PM-Hermes's H-stressors populate (after
# the WINDOW-OPEN above, before Phase-7 teardown kills the children). Wait for
# PM-Hermes's done-sentinel before the Phase-6 gate — else ⑥⑦⑨ false-FAIL on a
# straight-through run. Bounded poll (no infinite wait — banked until-loop-stall
# doctrine); timeout → FAIL (NON-VACUOUS: a missing sentinel fails the run, never
# default-passes). PM-Hermes touches ${HERMES_SENTINEL} on H-stress completion.
_step "Phase 5.5: PM-Hermes H-stress barrier"
HERMES_BARRIER_TIMEOUT="${HERMES_BARRIER_TIMEOUT:-600}"
_info "Waiting up to ${HERMES_BARRIER_TIMEOUT}s for PM-Hermes sentinel: ${HERMES_SENTINEL}"
_barrier_deadline=$(( $(date +%s) + HERMES_BARRIER_TIMEOUT ))
while [[ ! -f "${HERMES_SENTINEL}" ]]; do
    if [[ "$(date +%s)" -ge "${_barrier_deadline}" ]]; then
        _fail "PM-Hermes H-stress sentinel not received in ${HERMES_BARRIER_TIMEOUT}s (${HERMES_SENTINEL}) — criteria 6/7/9 would false-fail; aborting (FAIL-FAST)."
        exit 1
    fi
    sleep 5
done
_info "PM-Hermes sentinel received — settling 5s for async audit-write flush, then Phase-6."
sleep 5

# ---------------------------------------------------------------------------
# #55 late CONFIRM — AUTHORITATIVE prod-path proof (CEO bar item 1).
# ---------------------------------------------------------------------------
# By now the daemon has originated broker activity (internal-signals send_message during the
# Phase-5 stressors → tool_shim.get_broker() → _load_broker_secret()), so its INFO log line
# "broker-secret loaded from <path> (sha256-prefix=...)" is in daemon_run.log (the daemon runs
# logging.basicConfig(level=INFO) → server.py). daemon_run.log is the reliable file target: the
# harness-process loader line (spawn_taxonomy broker.register) goes to run_e2e's console/stderr,
# not a captured file. Path + sha256-prefix only — never the value.
# ★ NON-FLAKY (CEO forbids flaky gates): this is NOT a gating condition. If the line is still
# absent we emit an informational NOTE, never _fail / PROBE_FAIL / E2E_FAIL. The loader's
# correctness is INDEPENDENTLY proven by Phase-4 broker.register succeeding (ambient env is
# dropped, so a working register PROVES the file-loader sourced the secret) + the unit tests.
if grep -q "broker-secret loaded from" "${E2E}/logs/daemon_run.log" 2>/dev/null; then
    echo "[run_e2e] #55 PROD broker-secret loader CONFIRMED: $(grep -m1 "broker-secret loaded from" "${E2E}/logs/daemon_run.log")"
else
    echo "[run_e2e] #55 NOTE: no daemon file-loader line in daemon_run.log (non-gating). Prod-path is still proven: ambient inject was DROPPED, so the successful Phase-4/5 broker activity could only have authenticated via the file-sourced secret. See unit tests for direct loader coverage."
fi

# ---------------------------------------------------------------------------
# Phase 6: assert_clean_gate (16 criteria)
# ---------------------------------------------------------------------------
_step "Phase 6: assert_clean_gate"
# set-e-safety: run_e2e sources setup.sh (set -euo pipefail) → set -e is active here.
# A bare non-zero exit (the gate returns 2 on YELLOW) would abort before GATE_RC capture,
# skipping Phase-7 + the ⑬ re-check + verdict. `|| GATE_RC=$?` is a tested command (set-e-safe)
# and captures the real exit code. (Mirrors the run_stressor hardening.)
GATE_RC=0
HOME="${E2E_HOME}" "${VENV_PYTHON}" "${E2E_DIR}/assert_clean_gate.py" || GATE_RC=$?
GATE_YELLOW=0
if [[ "${GATE_RC}" -eq 2 ]]; then
    _info "Clean gate = YELLOW (labeled-gap, e.g. ④ daemon-hook-ingestion) — not a hard fail, not cutover-ready"
    GATE_YELLOW=1
elif [[ "${GATE_RC}" -ne 0 ]]; then
    _fail "Clean gate FAIL — E2E not cutover-ready"
    E2E_FAIL=1
fi

# ---------------------------------------------------------------------------
# Phase 7: teardown — EXPLICIT call so ⑬ parity result exists for re-check.
# The EXIT trap is also kept as a safety net (teardown.sh is idempotent).
# Ordering: Phase-6 gate ran with ⑬ DEFERRED (criterion_13 returned True because
# /tmp/e2e_teardown_parity_result.txt didn't exist yet). Now we:
#   1. Run teardown EXPLICITLY → teardown.sh writes the stable parity result to /tmp.
#   2. Re-check ⑬ by reading that result file.
#   3. Fold the real ⑬ result into E2E_FAIL before the final verdict.
# This ensures ⑬ is never silently passed on the deferred-True from Phase-6.
# ---------------------------------------------------------------------------
_step "Phase 7: teardown (explicit, so ⑬ parity result is available for re-check)"
# LOG-PRESERVE before the explicit teardown (teardown rm's .run/logs; the EXIT-trap preserve
# now runs too late). Preserve always so a Phase-6/⑬ failure stays diagnosable.
if [[ -n "${E2E:-}" ]] && [[ -d "${E2E}/logs" ]]; then
    _preserved="/tmp/e2e-run-logs-$(date +%Y%m%d-%H%M%S)-$$"
    cp -r "${E2E}/logs" "${_preserved}" 2>/dev/null \
        && _info "Preserved run logs (pre-teardown) -> ${_preserved}" \
        || _info "Log-preserve attempt failed (non-fatal)"
fi
_info "Running teardown explicitly (Phase-7)..."
bash "${E2E_DIR}/teardown.sh" || true

# ---------------------------------------------------------------------------
# Phase 7 post-teardown: ⑬ teardown-parity re-check (the REAL result).
# assert_clean_gate.py criterion_13 consumes /tmp/e2e_teardown_parity_result.txt,
# which teardown.sh writes in step-6 AFTER its live-write-marker check.
# The gate CANNOT read .run paths (removed by teardown) — reads /tmp only.
# ---------------------------------------------------------------------------
_step "Phase 7 post-teardown: ⑬ teardown-parity re-check"
TEARDOWN_PARITY_RESULT="/tmp/e2e_teardown_parity_result.txt"
if [[ -f "${TEARDOWN_PARITY_RESULT}" ]]; then
    _parity_content="$(cat "${TEARDOWN_PARITY_RESULT}" 2>/dev/null || echo "")"
    if [[ "${_parity_content}" == CLEAN* ]]; then
        _info "⑬ teardown-parity: clean (post-teardown)"
    else
        _fail "⑬ teardown-parity: live-write markers detected post-teardown — ${_parity_content}"
        E2E_FAIL=1
    fi
else
    _fail "⑬ teardown-parity: parity result file not written by teardown.sh (${TEARDOWN_PARITY_RESULT} absent)"
    E2E_FAIL=1
fi

# ---------------------------------------------------------------------------
# Final verdict (folds in the real ⑬ result from Phase-7 post-teardown re-check)
# ---------------------------------------------------------------------------
END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))
echo ""
if [[ "${E2E_FAIL}" -ne 0 ]]; then
    echo -e "${RED}======================================================${NC}" >&2
    echo -e "${RED}  E2E FAIL — not cutover-ready (elapsed: ${ELAPSED}s)  ${NC}" >&2
    echo -e "${RED}  Fix failures + re-run.                               ${NC}" >&2
    echo -e "${RED}======================================================${NC}" >&2
    exit 1
fi

# Report skip-annotated verdict (SKIP ≠ PASS — CEO §13 gate-arithmetic)
STRESSOR_PASS_COUNT=$(( 7 - STRESSOR_FAIL - STRESSOR_SKIP_COUNT ))
# YELLOW if ANY labeled-gap: A-S12 flagged-skip (⑮) OR the clean-gate RC=2 (e.g. ④). The GREEN
# "cutover-ready" headline requires BOTH STRESSOR_SKIP_COUNT==0 AND GATE_YELLOW==0 (no false-green).
if [[ "${STRESSOR_SKIP_COUNT}" -gt 0 ]] || [[ "${GATE_YELLOW}" -eq 1 ]]; then
    # SKIP ≠ PASS (CEO §13 gate-arithmetic). A-S12 maps to clean-gate criterion ⑮ (MCP-resources
    # caller-scoping), which passes VACUOUSLY when A-S12 is skipped (no scope-leak events to find) —
    # NOT a genuine pass. This is a PARTIAL gate: the headline MUST NOT read green / "cutover-ready" /
    # "All 16 met" (false-green). YELLOW + honest N-1/N so a skim/grep for PASS/cutover-ready stays clean.
    GATE_MET=$(( 16 - STRESSOR_SKIP_COUNT ))
    echo -e "${YELLOW}========================================================${NC}"
    echo -e "${YELLOW}  E2E COMPLETED — NOT a full clean-gate (${ELAPSED}s)${NC}"
    if [[ "${STRESSOR_SKIP_COUNT}" -gt 0 ]]; then
        echo -e "${YELLOW}  ${GATE_MET}/16 clean-gate criteria genuinely met + ${STRESSOR_SKIP_COUNT} FLAGGED-SKIP:${STRESSOR_SKIP_NAMES}${NC}"
        echo -e "${YELLOW}  criterion ⑮ (MCP-resources caller-scoping) = A-S12 SKIP — daemon-resource${NC}"
        echo -e "${YELLOW}  caller-scoping NOT exercised; deferred scope-question (with Kyle, #51-class).${NC}"
        echo -e "${YELLOW}  Phase-5 stressors: ${STRESSOR_PASS_COUNT} PASS + ${STRESSOR_SKIP_COUNT} SKIP (flagged).${NC}"
        echo -e "${YELLOW}  Cutover gate clean MODULO the flagged skip — pending the A-S12 scope-resolution.${NC}"
    fi
    if [[ "${GATE_YELLOW}" -eq 1 ]]; then
        echo -e "${YELLOW}  criterion ④ = YELLOW labeled-gap — daemon hook-ingestion non-functional for the${NC}"
        echo -e "${YELLOW}  Hermes-reg fleet (register_session zero prod callers → 401 at ingress); ACCEPTED #51-dormant (Kyle ruled).${NC}"
        echo -e "${YELLOW}  The TWO YELLOW items = ④ labeled-gap + A-S12 flagged-skip (⑮). NOT 16/16 green.${NC}"
    fi
    echo -e "${YELLOW}========================================================${NC}"
else
    echo -e "${GREEN}========================================================${NC}"
    echo -e "${GREEN}  E2E PASS — Artemis V3 cutover-ready (${ELAPSED}s)       ${NC}"
    echo -e "${GREEN}  All 16 clean-gate criteria met.                        ${NC}"
    echo -e "${GREEN}========================================================${NC}"
fi
exit 0
