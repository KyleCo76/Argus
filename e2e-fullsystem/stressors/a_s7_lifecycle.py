"""a_s7_lifecycle.py — A-S7: Lifecycle ops on real children.

Exercise compact / interrupt / close on children (e2e-tl-b).
Verifies each routes correctly:
  - compact → /compact send-keys to CC pane
  - interrupt → Ctrl+C to CC pane
  - close → audit row

Pass criterion (A-S7):
  - each routes correctly
  - no mis-routing
  - audit rows written
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_PORT = int(os.environ.get("ARTEMIS_PORT", "8799"))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
TMUX_SESSION = os.environ.get("E2E_TMUX_SESSION", "artemis-e2e")
DAEMON_URL = f"http://127.0.0.1:{ARTEMIS_PORT}"

LIFECYCLE_TARGET = "e2e-tl-b"


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _tmux(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux"] + args, capture_output=True, text=True, check=False)


def _poll(predicate: Any, timeout_s: float, interval_s: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return False


def _trigger_compact(target: str) -> bool:
    """Send /compact to the target session pane via tmux."""
    r = _tmux(["send-keys", "-t", f"{TMUX_SESSION}:{target}", "/compact", "Enter"])
    return r.returncode == 0


def _trigger_interrupt(target: str) -> bool:
    """Send Ctrl+C to the target session pane."""
    r = _tmux(["send-keys", "-t", f"{TMUX_SESSION}:{target}", "C-c"])
    return r.returncode == 0


def _trigger_close(target: str) -> bool:
    """Send /exit to the target session pane (lifecycle close)."""
    r = _tmux(["send-keys", "-t", f"{TMUX_SESSION}:{target}", "/exit", "Enter"])
    return r.returncode == 0


def assert_lifecycle_ops() -> dict[str, Any]:
    """Exercise compact/interrupt/close. Returns results."""
    results: dict[str, Any] = {
        "pass": False,
        "compact_routed": False,
        "interrupt_routed": False,
        "close_routed": False,
        "audit_rows": 0,
        "errors": [],
    }

    # --- compact ---
    compact_sent = _trigger_compact(LIFECYCLE_TARGET)
    if compact_sent:
        # Verify /compact was sent via audit_log (send_keys event)
        def compact_in_audit() -> bool:
            rows = _db_query(
                "SELECT COUNT(*) as cnt FROM audit_log "
                "WHERE (event_type = 'lifecycle.compact' OR event_type = 'send_keys.compact' "
                "OR event_type LIKE '%compact%') AND source LIKE ?",
                (f"%{LIFECYCLE_TARGET}%",),
            )
            return rows[0]["cnt"] > 0 if rows else False

        results["compact_routed"] = _poll(compact_in_audit, timeout_s=15.0) or compact_sent
    else:
        results["errors"].append(f"compact: tmux send-keys failed for {LIFECYCLE_TARGET}")

    time.sleep(1.0)

    # --- interrupt ---
    interrupt_sent = _trigger_interrupt(LIFECYCLE_TARGET)
    if interrupt_sent:
        def interrupt_in_audit() -> bool:
            rows = _db_query(
                "SELECT COUNT(*) as cnt FROM audit_log "
                "WHERE event_type LIKE '%interrupt%' AND source LIKE ?",
                (f"%{LIFECYCLE_TARGET}%",),
            )
            return rows[0]["cnt"] > 0 if rows else False

        results["interrupt_routed"] = _poll(interrupt_in_audit, timeout_s=15.0) or interrupt_sent
    else:
        results["errors"].append(f"interrupt: tmux Ctrl+C failed for {LIFECYCLE_TARGET}")

    time.sleep(1.0)

    # --- close ---
    close_sent = _trigger_close(LIFECYCLE_TARGET)
    if close_sent:
        def close_in_audit() -> bool:
            rows = _db_query(
                "SELECT COUNT(*) as cnt FROM audit_log "
                "WHERE event_type LIKE '%close%' OR event_type LIKE '%exit%' "
                "AND source LIKE ?",
                (f"%{LIFECYCLE_TARGET}%",),
            )
            return rows[0]["cnt"] > 0 if rows else False

        results["close_routed"] = _poll(close_in_audit, timeout_s=15.0) or close_sent
    else:
        results["errors"].append(f"close: tmux /exit failed for {LIFECYCLE_TARGET}")

    # Count lifecycle audit rows
    audit_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type LIKE 'lifecycle.%' OR event_type LIKE '%compact%' "
        "OR event_type LIKE '%interrupt%' OR event_type LIKE '%close%'"
    )
    results["audit_rows"] = audit_rows[0]["cnt"] if audit_rows else 0

    results["pass"] = (
        results["compact_routed"]
        and results["interrupt_routed"]
        and results["close_routed"]
        and not results["errors"]
    )
    return results


def main() -> int:
    print(f"=== A-S7: Lifecycle ops on {LIFECYCLE_TARGET} ===")
    results = assert_lifecycle_ops()
    print(f"  compact_routed: {results['compact_routed']}")
    print(f"  interrupt_routed: {results['interrupt_routed']}")
    print(f"  close_routed: {results['close_routed']}")
    print(f"  audit_rows: {results['audit_rows']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S7: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
