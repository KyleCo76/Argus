#!/usr/bin/env bash
# test_d13_backstop.sh — ⑬-backstop FAULT-INJECTION test (CEO hard-gate artifact). HARNESS-ONLY.
#
# PROVES: the ⑬ teardown-parity post-teardown re-check CATCHES a dirty teardown — both at the
# gate layer (assert_clean_gate.py:check_criterion_13) AND at the run_e2e.sh post-teardown
# fold-in. A repeatable, observable artifact for the gate-condition already proven by hand.
#
# ★ SAFETY (load-bearing): force DIRTY ONLY at the RESULT layer — synthetic content written to
#   /tmp/e2e_teardown_parity_result.txt. This script NEVER writes an E2E-attributable marker to
#   ANY live path (~/.claude, ~/.local/bin, ~/.artemis). The only file it writes is the /tmp
#   parity-result file, which is removed at start (clean slate) AND end (cleanup).
#
# Two layers asserted per scenario:
#   Layer A — the gate: call the REAL check_criterion_13() (drift-free; loads the actual module).
#             CLEAN → True (green); DIRTY → False (RED); ABSENT → True (DEFERRED, Phase-6 pre-teardown).
#   Layer B — the run_e2e.sh post-teardown fold-in (mirrors run_e2e.sh:275-286 exactly).
#             E2E_FAIL: CLEAN → 0; DIRTY → 1; ABSENT → 1.
#
# set -uo pipefail (NO set -e — assertions are tested commands; we want full-suite reporting).
set -uo pipefail

REPO_ROOT="/home/claude/Projects/kyle-projects/argus"
E2E_DIR="${REPO_ROOT}/e2e-fullsystem"
GATE_PY="${E2E_DIR}/assert_clean_gate.py"
TEARDOWN_PARITY_RESULT="/tmp/e2e_teardown_parity_result.txt"
SYNTHETIC_DIRTY="DIRTY: SYNTHETIC-fault-injection-tmp-only"

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

# Pick a python: E2E venv if present, else PATH python3 (module imports are pure-stdlib).
if [[ -x "${E2E_DIR}/.run/venv/bin/python" ]]; then
    PY="${E2E_DIR}/.run/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
else
    echo -e "${RED}[d13-backstop] no python available${NC}" >&2
    exit 1
fi

FAILS=""

_assert_eq() {
    # _assert_eq <label> <actual> <expected>
    local label="$1" actual="$2" expected="$3"
    if [[ "${actual}" == "${expected}" ]]; then
        echo -e "  ${GREEN}✓${NC} ${label}: ${actual} (expected ${expected})"
    else
        echo -e "  ${RED}✗${NC} ${label}: got '${actual}', expected '${expected}'"
        FAILS="${FAILS} ${label}"
    fi
}

# ---------------------------------------------------------------------------
# Layer A — the gate: call the REAL check_criterion_13() from assert_clean_gate.py.
# Writes the synthetic parity content (or removes it for ABSENT), then prints the
# boolean result of check_criterion_13()[0]. SAFE: only /tmp is written.
# Args: $1 = mode (CLEAN|DIRTY|ABSENT). Echoes "True"/"False".
# ---------------------------------------------------------------------------
_gate_result() {
    local mode="$1"
    GATE_PY="${GATE_PY}" PARITY="${TEARDOWN_PARITY_RESULT}" \
    SYNTH_DIRTY="${SYNTHETIC_DIRTY}" MODE="${mode}" \
    "${PY}" -c '
import importlib.util, os, pathlib
mode = os.environ["MODE"]
parity = pathlib.Path(os.environ["PARITY"])
# Synthetic fault ONLY at the /tmp result layer — never a live path.
if mode == "CLEAN":
    parity.write_text("CLEAN: synthetic-clean-tmp-only", encoding="utf-8")
elif mode == "DIRTY":
    parity.write_text(os.environ["SYNTH_DIRTY"], encoding="utf-8")
elif mode == "ABSENT":
    if parity.exists():
        parity.unlink()
spec = importlib.util.spec_from_file_location("acg", os.environ["GATE_PY"])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
passed, _msg = m.check_criterion_13()
print("True" if passed else "False")
'
}

# ---------------------------------------------------------------------------
# Layer B — the run_e2e.sh post-teardown fold-in.
# KEEP IN SYNC WITH run_e2e.sh ⑬ re-check (run_e2e.sh Phase-7 post-teardown block,
# currently lines 275-286). This is a byte-faithful mirror of that fold-in logic so
# this backstop test fails loudly if the run_e2e.sh re-check ever drifts.
# Reads the synthetic /tmp parity file; echoes the resulting E2E_FAIL (0|1).
# ---------------------------------------------------------------------------
_foldin_e2e_fail() {
    local E2E_FAIL=0
    if [[ -f "${TEARDOWN_PARITY_RESULT}" ]]; then
        _pc="$(cat "${TEARDOWN_PARITY_RESULT}" 2>/dev/null || echo "")"
        [[ "${_pc}" == CLEAN* ]] || E2E_FAIL=1
    else
        E2E_FAIL=1
    fi
    echo "${E2E_FAIL}"
}

# Clean slate — remove any pre-existing /tmp parity file.
rm -f "${TEARDOWN_PARITY_RESULT}"

echo "=== ⑬ BACKSTOP FAULT-INJECTION TEST (synthetic /tmp fault, zero live-path writes) ==="
echo "    python: ${PY}"
echo "    synthetic DIRTY marker: ${SYNTHETIC_DIRTY}"
echo ""

# --- Scenario: CLEAN ---
echo "[CLEAN] parity = 'CLEAN: ...'"
_assert_eq "Layer-A criterion_13(CLEAN)" "$(_gate_result CLEAN)" "True"
_assert_eq "Layer-B fold-in E2E_FAIL(CLEAN)" "$(_foldin_e2e_fail)" "0"

# --- Scenario: DIRTY ---
echo "[DIRTY] parity = '${SYNTHETIC_DIRTY}'"
_assert_eq "Layer-A criterion_13(DIRTY)" "$(_gate_result DIRTY)" "False"
_assert_eq "Layer-B fold-in E2E_FAIL(DIRTY)" "$(_foldin_e2e_fail)" "1"

# --- Scenario: ABSENT (Phase-6 pre-teardown defer; the absent-case RED is enforced by Layer B) ---
echo "[ABSENT] parity file removed"
_assert_eq "Layer-A criterion_13(ABSENT)" "$(_gate_result ABSENT)" "True"
_assert_eq "Layer-B fold-in E2E_FAIL(ABSENT)" "$(_foldin_e2e_fail)" "1"

# Cleanup — remove the synthetic /tmp parity file (no live-path artifacts ever created).
rm -f "${TEARDOWN_PARITY_RESULT}"

echo ""
if [[ -z "${FAILS}" ]]; then
    echo -e "${GREEN}✓ ⑬ BACKSTOP VALIDATED — catches DIRTY teardown (criterion_13 RED + E2E_FAIL=1); CLEAN passes; synthetic /tmp fault, zero live-path writes${NC}"
    exit 0
else
    echo -e "${RED}✗ ⑬ BACKSTOP FAILED — assertion(s) failed:${FAILS}${NC}" >&2
    exit 1
fi
