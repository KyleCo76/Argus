"""a_s5_budget_ladder.py — A-S5 ★: Budget monitor READ+RECORD + statusline augment.

PRODUCER-BOUNDARY NOTE (required): A-S5 injects a synthetic rate-limits.json at
the PRODUCER boundary because the upstream (real Anthropic account 5h/7d rate-limit
poll) is NOT E2E-controllable. The test exercises the monitor READ+RECORD CONSUMER
path: file inject → BudgetMonitor poll (_POLL_INTERVAL=30s) → _read_rate_limits +
_extract_pcts → INSERT INTO budget_history (recorded_at, five_hour_pct, ...).

SINK NOTE (gate-1 redirect): the threshold-crossing EMISSION
(argus.budget.threshold_crossed) is an IN-PROCESS EventRouter broadcast — it is
NOT externally persisted to audit_log in V3 (audit-tag persistence is V4-reserved
ADD_AUDIT_TAG; the emission is V3-unit-tested via bus-capture in
artemis/daemon/e2e_cross_phase_test.py). The E2E-OBSERVABLE boundary is the
budget_history TABLE the monitor writes every poll. So A-S5 asserts the injected
value 72 appears in budget_history with recorded_at >= ts_inject (proves the monitor
CONSUMED + RECORDED the injected file). Non-vacuous: the SPECIFIC injected value 72.0
appears in the real sink, not "any row".

Inject: five_hour.used_percentage=72, seven_day.used_percentage=5 (well below 70, <98).

Pass criterion (A-S5 ★):
  - budget_history row with five_hour_pct == 72.0 AND recorded_at >= ts_inject
    (monitor read + recorded the injected file)
  - statusline augment renders non-blank (Bug-C live)
  - no force_exit triggered (budget stays <98%)
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
E2E_HOME = Path(os.environ.get("E2E_HOME", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
WRAPPER_PATH = E2E_HOME / ".local" / "bin" / "artemis-statusline-wrapper.sh"

# Rate-limits.json injection path (F-a, re-run#12 producer-collision fix):
# inject into the daemon's ARTEMIS_RATE_LIMITS_PATH read-path — a wrapper-FREE file
# under .run/.artemis/state that NO statusline wrapper writes. The legacy HOME-relative
# path (E2E_HOME/.artemis/state/rate-limits.json) is ALSO the children's statusline
# write-target, so injecting there was clobbered by the real rate-limits every tick
# (re-run#12 root-cause). Env-unset fallback = legacy path (standalone runs).
_RL_ENV = os.environ.get("ARTEMIS_RATE_LIMITS_PATH")
RATE_LIMITS_PATH = (
    Path(_RL_ENV) if _RL_ENV else E2E_HOME / ".artemis" / "state" / "rate-limits.json"
)

# BudgetMonitor poll interval = 30s (artemis/budget/_background.py:_POLL_INTERVAL)
# Wait ≥2 poll intervals (65s) to guarantee at least one full tick reads the file.
_POLL_COVER_S = 65.0

# Inject: 5h at 72% (≥70 → fires 70-band in-process; <80; <98 → no force_exit)
# Seven-day at 5% (well below 70 → no 7d threshold fires)
_INJECT_FIVE_HOUR_PCT = 72.0
_INJECT_SEVEN_DAY_PCT = 5.0


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _poll(predicate: Any, timeout_s: float, interval_s: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return False


def _inject_rate_limits() -> tuple[bool, str]:
    """Write synthetic rate-limits.json at ARTEMIS_RATE_LIMITS_PATH (wrapper-free).

    Schema confirmed from artemis/budget/_background.py _extract_pcts:
      data["rate_limits"]["five_hour"]["used_percentage"]
      data["rate_limits"]["seven_day"]["used_percentage"]

    Returns (ok, error_msg).
    """
    if not E2E_HOME or str(E2E_HOME) == ".":
        return False, "E2E_HOME not set or invalid"

    state_dir = RATE_LIMITS_PATH.parent
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, f"mkdir {state_dir} failed: {exc}"

    payload = {
        "rate_limits": {
            "five_hour": {
                "used_percentage": _INJECT_FIVE_HOUR_PCT,
            },
            "seven_day": {
                "used_percentage": _INJECT_SEVEN_DAY_PCT,
            },
        }
    }
    try:
        RATE_LIMITS_PATH.write_text(json.dumps(payload))
    except OSError as exc:
        return False, f"write {RATE_LIMITS_PATH} failed: {exc}"

    return True, ""


def _injected_value_recorded(ts_inject: int) -> bool:
    """True if budget_history has a row with five_hour_pct == 72.0 AND
    recorded_at >= ts_inject.

    SPECIFIC non-vacuous assert: the monitor read the injected rate-limits.json
    (five_hour.used_percentage=72), extracted 72.0 via _extract_pcts, and recorded
    it. Not "any row" — the injected value 72.0 in the recorded snapshot.
    Float compared with a small tolerance (REAL column round-trip).
    """
    rows = _db_query(
        "SELECT five_hour_pct FROM budget_history WHERE recorded_at >= ?",
        (ts_inject,),
    )
    for row in rows:
        val = row["five_hour_pct"]
        if val is not None and abs(float(val) - _INJECT_FIVE_HOUR_PCT) < 0.01:
            return True
    return False


def assert_budget_ladder() -> dict[str, Any]:
    """Inject rate-limits.json, wait ≥2 poll intervals, assert the injected
    value 72.0 appears in budget_history (the real monitor sink)."""
    results: dict[str, Any] = {
        "pass": False,
        "inject_ok": False,
        "rate_limits_path": str(RATE_LIMITS_PATH),
        "injected_value_recorded": False,
        "budget_history_rows_after_inject": 0,
        "statusline_renders": False,
        "force_exit_fired": False,
        "errors": [],
    }

    # --- Step 1: Inject synthetic rate-limits.json ---
    inject_ok, inject_err = _inject_rate_limits()
    results["inject_ok"] = inject_ok
    if not inject_ok:
        results["errors"].append(f"rate-limits inject failed: {inject_err}")
        return results

    ts_inject = int(time.time())
    print(f"  [A-S5] injected rate-limits.json at {RATE_LIMITS_PATH} "
          f"(five_hour_pct={_INJECT_FIVE_HOUR_PCT}, seven_day_pct={_INJECT_SEVEN_DAY_PCT}) "
          f"ts_inject={ts_inject}")
    print(f"  [A-S5] waiting {_POLL_COVER_S}s (≥2×_POLL_INTERVAL=30s) for BudgetMonitor tick...")

    # --- Step 2: Wait ≥2 poll intervals, then poll budget_history for the value ---
    # Cover ≥2 poll intervals (65s); sleep first to let ≥1 tick fire, then _poll
    # the remainder in case the tick lands sooner. Total: ~95s.
    time.sleep(_POLL_COVER_S)

    recorded_ok = _poll(
        lambda: _injected_value_recorded(ts_inject),
        timeout_s=30.0,
        interval_s=2.0,
    )
    results["injected_value_recorded"] = recorded_ok

    if not recorded_ok:
        results["errors"].append(
            f"no budget_history row with five_hour_pct=={_INJECT_FIVE_HOUR_PCT} "
            f"and recorded_at>={ts_inject} within poll window — "
            "monitor did NOT consume+record the injected rate-limits.json"
        )

    # Diagnostics: total budget_history rows recorded after injection
    after_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM budget_history WHERE recorded_at >= ?",
        (ts_inject,),
    )
    results["budget_history_rows_after_inject"] = after_rows[0]["cnt"] if after_rows else 0

    # --- Step 3: Statusline wrapper renders non-blank (Bug-C live validation) ---
    if WRAPPER_PATH.exists():
        try:
            out = subprocess.run(
                ["sh", str(WRAPPER_PATH)],
                capture_output=True, text=True, timeout=5.0
            )
            if out.stdout.strip():
                results["statusline_renders"] = True
            else:
                results["errors"].append("statusline wrapper rendered blank output")
        except subprocess.TimeoutExpired:
            results["errors"].append("statusline wrapper timed out")
        except Exception as exc:
            results["errors"].append(f"statusline wrapper error: {exc}")
    else:
        results["errors"].append(f"statusline wrapper not found at {WRAPPER_PATH}")

    # --- Step 4: Verify no force-exit fired (budget must stay <98%) ---
    force_exit_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'budget.force_exit' OR event_type LIKE '%force_exit%'"
    )
    results["force_exit_fired"] = (
        force_exit_rows[0]["cnt"] > 0 if force_exit_rows else False
    )
    if results["force_exit_fired"]:
        results["errors"].append("force_exit event fired (budget exceeded 98%)")

    results["pass"] = (
        inject_ok
        and recorded_ok
        and results["statusline_renders"]
        and not results["force_exit_fired"]
        and not results["errors"]
    )
    return results


def main() -> int:
    print("=== A-S5: Budget monitor READ+RECORD + statusline ===")
    print("  [NOTE] A-S5 injects at the PRODUCER boundary (real account poll not "
          "E2E-controllable); exercises monitor READ+RECORD consumer path.")
    print("  [NOTE] threshold_crossed EMISSION is in-process EventRouter broadcast "
          "(not externally persisted in V3 — V4-reserved); A-S5 asserts the "
          "E2E-observable budget_history sink.")
    results = assert_budget_ladder()
    print(f"  inject_ok: {results['inject_ok']}  path: {results['rate_limits_path']}")
    rec = results["injected_value_recorded"]
    print(f"  injected value 72.0 recorded in budget_history: {rec}")
    print(f"  budget_history rows after inject: {results['budget_history_rows_after_inject']}")
    print(f"  statusline renders: {results['statusline_renders']}")
    print(f"  force_exit fired: {results['force_exit_fired']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S5: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
