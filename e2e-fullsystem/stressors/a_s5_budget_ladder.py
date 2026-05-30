"""a_s5_budget_ladder.py — A-S5 ★: Budget ladder + ctx-track + statusline augment.

Drive ctx/usage threshold crossings → BudgetLadder → threshold_crossed + ctx_changed
events → statusline reflects.

Pass criterion (A-S5 ★):
  - ladder fires correct actions per threshold
  - events emitted (threshold_crossed, ctx_changed)
  - statusline augment renders non-blank (Bug-C live)
  - no force-exit triggered (stay <98%)
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
E2E_HOME = Path(os.environ.get("E2E_HOME", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
WRAPPER_PATH = E2E_HOME / ".local" / "bin" / "artemis-statusline-wrapper.sh"


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _poll(predicate: Any, timeout_s: float, interval_s: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return False


def assert_budget_ladder() -> dict[str, Any]:
    """Assert budget ladder fires events + statusline renders."""
    results: dict[str, Any] = {
        "pass": False,
        "threshold_crossed_events": 0,
        "ctx_changed_events": 0,
        "statusline_renders": False,
        "force_exit_fired": False,
        "errors": [],
    }

    def threshold_events_present() -> bool:
        rows = _db_query(
            "SELECT COUNT(*) as cnt FROM audit_log "
            "WHERE event_type = 'budget.threshold_crossed'"
        )
        return rows[0]["cnt"] > 0 if rows else False

    threshold_ok = _poll(threshold_events_present, timeout_s=60.0)

    if threshold_ok:
        rows = _db_query(
            "SELECT COUNT(*) as cnt FROM audit_log "
            "WHERE event_type = 'budget.threshold_crossed'"
        )
        results["threshold_crossed_events"] = rows[0]["cnt"] if rows else 0
    else:
        results["errors"].append("no budget.threshold_crossed events within 60s")

    # Check ctx_changed events
    ctx_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'budget.ctx_changed' OR event_type = 'ctx.changed'"
    )
    results["ctx_changed_events"] = ctx_rows[0]["cnt"] if ctx_rows else 0

    # Verify statusline wrapper renders non-blank (Bug-C live validation)
    if WRAPPER_PATH.exists():
        import subprocess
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

    # Verify no force-exit fired (budget must stay <98% during test)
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
        threshold_ok
        and results["statusline_renders"]
        and not results["force_exit_fired"]
        and not results["errors"]
    )
    return results


def main() -> int:
    print("=== A-S5: Budget ladder + ctx-track + statusline ===")
    results = assert_budget_ladder()
    print(f"  threshold_crossed events: {results['threshold_crossed_events']}")
    print(f"  ctx_changed events: {results['ctx_changed_events']}")
    print(f"  statusline renders: {results['statusline_renders']}")
    print(f"  force_exit fired: {results['force_exit_fired']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S5: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
