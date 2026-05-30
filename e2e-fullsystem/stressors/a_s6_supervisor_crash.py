"""a_s6_supervisor_crash.py — A-S6: Supervisor failure-detect + restart-backoff.

Assertion sink: ``audit_log`` ``event_type='state_transition'`` (plugin supervisor).

Asserts the spawn-FAILURE restart-backoff path (the E2E's plugins fail their
external-daemon dep). The on_exit-HEALTHY-crash trigger is a labeled gap
(F-a6, deferred). NOT a phantom — reads the real ``state_transition`` sink.

Pass criterion (A-S6):
  - supervisor detected spawn-failure (spawning→failed_backoff)
  - restart-backoff curve asserted SPECIFICALLY: delays ≈ 1,2,4,8,16s (±1s)
  - ≥3 restart cycles (non-vacuous curve verification)
  - max-5/60s gate honored (no rolling 60s window exceeds 5 restarts)
  - ≥6 state_transition audit rows for the target plugin
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"

# Documented supervisor contract (artemis/plugin/state_machine.py:26-29) — assert AGAINST it.
_BACKOFF_CURVE_PREFIX = (1, 2, 4, 8, 16)   # _BACKOFF_CURVE[0:5]
_MAX_RESTARTS_PER_WINDOW = 5
_RESTART_WINDOW_SECONDS = 60.0
_MIN_RESTART_CYCLES = 3                     # need >=3 cycles to prove the increasing curve
_TS_TOL = 1                                 # integer-second ts rounding tolerance


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def assert_supervisor_restart_backoff() -> dict[str, Any]:
    """Assert the V3 plugin-supervisor restart-backoff curve at the state_transition audit sink.

    Reads state_transition rows (the REAL sink), groups by plugin_id,
    extracts restart cycles and ts-delta-derived backoff delays, and
    asserts the SPECIFIC exponential curve (1,2,4,8,16s ±1s tolerance),
    non-vacuous cycle count, and max-restart gate.
    """
    results: dict[str, Any] = {
        "pass": False,
        "failure_detected": False,
        "restart_backoff_curve_ok": False,
        "max_restart_gate_honored": True,
        "target_plugin": None,
        "restart_cycle_count": 0,
        "backoff_delays": [],
        "audit_rows": 0,
        "errors": [],
    }

    # Query all state_transition rows from the REAL sink (not phantom event_types)
    raw_rows = _db_query(
        "SELECT ts, plugin_id, details FROM audit_log "
        "WHERE source='plugin' AND event_type='state_transition' "
        "ORDER BY ts ASC"
    )

    if not raw_rows:
        results["errors"].append(
            "no state_transition rows in audit_log — "
            "daemon may not have booted or plugins never attempted spawning"
        )
        return results

    # Parse details JSON → (ts, plugin_id, frm, to, reason)
    parsed: list[dict[str, Any]] = []
    for row in raw_rows:
        try:
            details = json.loads(row["details"])
            parsed.append({
                "ts": row["ts"],
                "plugin_id": row["plugin_id"],
                "frm": details.get("from", ""),
                "to": details.get("to", ""),
                "reason": details.get("reason"),
            })
        except (json.JSONDecodeError, KeyError):
            # Skip malformed rows; don't fail hard
            pass

    # Group by plugin_id and collect restart cycle data
    from collections import defaultdict
    plugin_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in parsed:
        plugin_rows[p["plugin_id"]].append(p)

    # Per plugin: walk rows in ts order, collect detections/restarts/disables
    best_plugin: str | None = None
    best_restart_count = 0

    plugin_cycles: dict[str, dict[str, Any]] = {}
    for plugin_id, rows in plugin_rows.items():
        detections: list[dict[str, Any]] = []
        restarts: list[dict[str, Any]] = []
        disables: list[dict[str, Any]] = []
        for r in rows:
            if r["frm"] == "spawning" and r["to"] == "failed_backoff":
                detections.append(r)
            elif (
                r["frm"] == "failed_backoff"
                and r["to"] == "spawning"
                and r["reason"] == "restart-after-backoff"
            ):
                restarts.append(r)
            elif r["to"] == "disabled":
                disables.append(r)
        plugin_cycles[plugin_id] = {
            "detections": detections,
            "restarts": restarts,
            "disables": disables,
            "total_rows": len(rows),
        }
        if len(restarts) > best_restart_count:
            best_restart_count = len(restarts)
            best_plugin = plugin_id

    # Pick target plugin — must have >= _MIN_RESTART_CYCLES
    if best_plugin is None or best_restart_count < _MIN_RESTART_CYCLES:
        results["errors"].append(
            "no plugin exhibited the restart-backoff cycle — "
            "F-c6 assumes E2E plugins fail to spawn; if they spawned HEALTHY, "
            "A-S6 needs re-scoping (flag TL)"
        )
        return results

    target = plugin_cycles[best_plugin]
    detections = target["detections"]
    restarts = target["restarts"]

    results["target_plugin"] = best_plugin
    results["restart_cycle_count"] = len(restarts)
    results["audit_rows"] = target["total_rows"]

    # --- assertion 1: failure_detected ---
    results["failure_detected"] = len(detections) >= 1
    if not results["failure_detected"]:
        results["errors"].append(
            f"plugin {best_plugin}: no spawning→failed_backoff transition detected"
        )

    # --- assertion 2: restart_backoff_curve_ok ---
    # Derive backoff delays from ts-deltas:
    # delay_i = ts(restart_i) − ts(preceding failed_backoff_i)
    # We pair each restart with the detection that immediately preceded it.
    backoff_delays: list[int] = []
    for restart_row in restarts:
        # Find the last detection BEFORE this restart
        preceding_det: dict[str, Any] | None = None
        for d in detections:
            if d["ts"] <= restart_row["ts"]:
                preceding_det = d
            else:
                break
        if preceding_det is not None:
            delay = restart_row["ts"] - preceding_det["ts"]
            backoff_delays.append(delay)

    results["backoff_delays"] = backoff_delays

    n_check = min(len(backoff_delays), len(_BACKOFF_CURVE_PREFIX))
    curve_ok = True
    curve_errors: list[str] = []

    if len(restarts) < _MIN_RESTART_CYCLES:
        curve_ok = False
        curve_errors.append(
            f"only {len(restarts)} restart cycles; need >= {_MIN_RESTART_CYCLES}"
        )
    else:
        # Verify delays are non-decreasing
        for i in range(1, len(backoff_delays)):
            if backoff_delays[i] < backoff_delays[i - 1]:
                curve_ok = False
                curve_errors.append(
                    f"delays not non-decreasing at index {i}: "
                    f"{backoff_delays[i]} < {backoff_delays[i - 1]}"
                )
                break

        # Verify each delay matches the expected curve within tolerance
        for i in range(n_check):
            expected = _BACKOFF_CURVE_PREFIX[i]
            observed = backoff_delays[i]
            if abs(observed - expected) > _TS_TOL:
                curve_ok = False
                curve_errors.append(
                    f"backoff_delays[{i}]={observed}s, expected ≈{expected}s "
                    f"(±{_TS_TOL}s tolerance); curve mismatch"
                )

    results["restart_backoff_curve_ok"] = curve_ok
    if not curve_ok:
        results["errors"].extend(curve_errors)

    # --- assertion 3: max_restart_gate_honored ---
    # Check no rolling 60s window contains > _MAX_RESTARTS_PER_WINDOW restart events
    restart_ts_list = [r["ts"] for r in restarts]
    gate_ok = True
    for i, ts_i in enumerate(restart_ts_list):
        window_count = sum(
            1 for ts_j in restart_ts_list if ts_i <= ts_j < ts_i + _RESTART_WINDOW_SECONDS
        )
        if window_count > _MAX_RESTARTS_PER_WINDOW:
            gate_ok = False
            results["errors"].append(
                f"rolling 60s window starting at ts={ts_i} contains "
                f"{window_count} restarts > max {_MAX_RESTARTS_PER_WINDOW}"
            )
            break
    results["max_restart_gate_honored"] = gate_ok

    # --- assertion 4: audit_rows >= 6 ---
    if results["audit_rows"] < 6:
        results["errors"].append(
            f"only {results['audit_rows']} state_transition rows for {best_plugin}; need >= 6"
        )

    # PASS = all core assertions hold + no errors
    results["pass"] = (
        results["failure_detected"]
        and results["restart_backoff_curve_ok"]
        and results["max_restart_gate_honored"]
        and results["audit_rows"] >= 6
        and not results["errors"]
    )
    return results


def main() -> int:
    print("=== A-S6: Supervisor failure-detect + restart-backoff (plugin state_transition sink)")
    results = assert_supervisor_restart_backoff()
    print(f"  target_plugin: {results['target_plugin']}")
    print(f"  failure_detected: {results['failure_detected']}")
    print(f"  restart_cycle_count: {results['restart_cycle_count']}")
    print(f"  backoff_delays: {results['backoff_delays']}")
    print(f"  restart_backoff_curve_ok: {results['restart_backoff_curve_ok']}")
    print(f"  max_restart_gate_honored: {results['max_restart_gate_honored']}")
    print(f"  audit_rows: {results['audit_rows']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S6: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
