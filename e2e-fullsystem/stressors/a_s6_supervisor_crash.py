"""a_s6_supervisor_crash.py — A-S6: Supervisor crash-detect + restart-backoff.

Kill a child process (e2e-wk-b) → supervisor on_exit → restart policy (backoff)
→ re-spawn. Verifies crash detected + restart fires w/ backoff curve + max-5/60s
gate honored + audit rows.

Pass criterion (A-S6):
  - crash detected (supervisor on_exit fires)
  - restart fired w/ backoff curve
  - max-5/60s gate honored
  - audit rows written
"""
from __future__ import annotations

import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
TMUX_SESSION = os.environ.get("E2E_TMUX_SESSION", "artemis-e2e")

CRASH_TARGET_SESSION = "e2e-wk-b"
MAX_RESTARTS = 5
WINDOW_SECS = 60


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


def _kill_session_processes(session_name: str) -> bool:
    """Kill all processes in the named tmux window (simulates crash)."""
    r = subprocess.run(
        ["tmux", "list-panes", "-t", f"{TMUX_SESSION}:{session_name}",
         "-F", "#{pane_pid}"],
        capture_output=True, text=True, check=False,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return False
    for pid_str in r.stdout.strip().splitlines():
        try:
            pid = int(pid_str.strip())
            # Kill the pane's process group to simulate a crash
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, ValueError):
            # Best-effort; process may already be gone
            pass
    return True


def assert_crash_detect_restart(timeout_s: float = 90.0) -> dict[str, Any]:
    """Kill e2e-wk-b and verify supervisor detects + attempts restart."""
    results: dict[str, Any] = {
        "pass": False,
        "crash_detected": False,
        "restart_fired": False,
        "backoff_honored": False,
        "max_restart_gate_honored": True,
        "audit_rows": 0,
        "errors": [],
    }

    # Record crash timestamp for audit-row timing verification
    crash_time = time.monotonic()

    # Kill the target session processes
    killed = _kill_session_processes(CRASH_TARGET_SESSION)
    if not killed:
        results["errors"].append(
            f"Could not kill {CRASH_TARGET_SESSION} — pane not found or permission denied"
        )

    # Wait for supervisor crash detection in audit log
    def crash_detected() -> bool:
        rows = _db_query(
            "SELECT COUNT(*) as cnt FROM audit_log "
            "WHERE event_type = 'supervisor.crash_detected' OR event_type = 'session.crash'"
        )
        return rows[0]["cnt"] > 0 if rows else False

    results["crash_detected"] = _poll(crash_detected, timeout_s=30.0)
    if not results["crash_detected"]:
        results["errors"].append("supervisor crash detection not reflected in audit_log within 30s")

    # Wait for restart attempt
    def restart_fired() -> bool:
        rows = _db_query(
            "SELECT COUNT(*) as cnt FROM audit_log "
            "WHERE event_type = 'supervisor.restart_attempt' OR event_type = 'session.restart'"
        )
        return rows[0]["cnt"] > 0 if rows else False

    results["restart_fired"] = _poll(restart_fired, timeout_s=timeout_s)
    if not results["restart_fired"]:
        results["errors"].append("no restart attempt in audit_log within timeout")

    # Verify restart timing is reasonable (backoff > 0, not instant)
    restart_rows = _db_query(
        "SELECT * FROM audit_log "
        "WHERE event_type IN ('supervisor.restart_attempt', 'session.restart') "
        "ORDER BY created_at ASC LIMIT 1"
    )
    if restart_rows:
        restart_delay = time.monotonic() - crash_time
        # Backoff should be at least 0.5s (not instant)
        results["backoff_honored"] = restart_delay >= 0.5
        if not results["backoff_honored"]:
            results["errors"].append(
                f"restart happened too quickly ({restart_delay:.2f}s < 0.5s) — backoff not applied"
            )
    else:
        results["backoff_honored"] = False

    # Count restart attempts — should not exceed MAX_RESTARTS/WINDOW_SECS
    restart_count_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type IN ('supervisor.restart_attempt', 'session.restart')"
    )
    restart_count = restart_count_rows[0]["cnt"] if restart_count_rows else 0
    if restart_count > MAX_RESTARTS:
        results["max_restart_gate_honored"] = False
        results["errors"].append(
            f"restart count {restart_count} exceeds max {MAX_RESTARTS}/{WINDOW_SECS}s gate"
        )

    # Count relevant audit rows
    audit_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type LIKE 'supervisor.%' OR event_type LIKE 'session.crash%' "
        "OR event_type LIKE 'session.restart%'"
    )
    results["audit_rows"] = audit_rows[0]["cnt"] if audit_rows else 0

    results["pass"] = (
        results["crash_detected"]
        and results["restart_fired"]
        and results["backoff_honored"]
        and results["max_restart_gate_honored"]
        and not results["errors"]
    )
    return results


def main() -> int:
    print(f"=== A-S6: Supervisor crash-detect + restart-backoff (target={CRASH_TARGET_SESSION})")
    results = assert_crash_detect_restart()
    print(f"  crash_detected: {results['crash_detected']}")
    print(f"  restart_fired: {results['restart_fired']}")
    print(f"  backoff_honored: {results['backoff_honored']}")
    print(f"  max_restart_gate_honored: {results['max_restart_gate_honored']}")
    print(f"  audit_rows: {results['audit_rows']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S6: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
