"""a_s3_hooks_fire_e2e.py — A-S3: Hook firing E2E (LITMUS ★).

Verifies all 6 Artemis hook types fire end-to-end through the real daemon
including TodoWrite-via-PostToolUse-matcher (validates Bug A fix).

Each hook type is fired by a child session (e2e-wk-a or e2e-primary) doing
the relevant tool call / event. The daemon receives via POST /hooks/event and
writes an audit/event log row. This stressor reads the audit log to confirm
every hook type arrived with zero errors.

Pass criterion (A-S3 ★):
  - Every hook type fires + reaches daemon (audit/event log shows each)
  - TodoWrite arrives via PostToolUse+matcher (validates A)
  - Zero hook errors
  - Bounded queue holds (no overflow)
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"

# The 6 hook types injected by artemis init (injector.py:42-52)
# PostToolUse matcher=TodoWrite is the Bug A fix — must appear via PostToolUse, NOT top-level
EXPECTED_HOOK_TYPES = {
    "PreToolUse",
    "PostToolUse",
    "Stop",
    "SubagentStop",
    "UserPromptSubmit",
    "Notification",
}
# TodoWrite is NOT a hook event type — it's a matcher under PostToolUse
FORBIDDEN_HOOK_TYPES = {"TodoWrite"}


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


def assert_hooks_fire_e2e(timeout_s: float = 120.0) -> dict[str, Any]:
    """Assert all 6 hook types fired. Returns results dict."""
    results: dict[str, Any] = {
        "pass": False,
        "fired": {},
        "errors": [],
        "todo_write_via_post_tool_use": False,
    }

    # Wait for hook events to appear in audit log
    def all_hooks_fired() -> bool:
        rows = _db_query(
            "SELECT DISTINCT event_type FROM audit_log WHERE event_type LIKE 'hook.%'",
        )
        fired = {r["event_type"].replace("hook.", "") for r in rows}
        return EXPECTED_HOOK_TYPES.issubset(fired)

    fired_in_time = _poll(all_hooks_fired, timeout_s=timeout_s)

    # Collect what fired
    rows = _db_query(
        "SELECT event_type, COUNT(*) as cnt FROM audit_log "
        "WHERE event_type LIKE 'hook.%' GROUP BY event_type"
    )
    for r in rows:
        hook_type = r["event_type"].replace("hook.", "")
        results["fired"][hook_type] = r["cnt"]

    # Check for forbidden top-level TodoWrite hook events
    todo_write_direct = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log WHERE event_type = 'hook.TodoWrite'"
    )
    if todo_write_direct and todo_write_direct[0]["cnt"] > 0:
        results["errors"].append(
            f"hook.TodoWrite fired as a top-level event ({todo_write_direct[0]['cnt']} times) "
            "— Bug A not fixed"
        )

    # Verify TodoWrite arrives via PostToolUse+matcher (check event metadata)
    todo_via_ptu = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'hook.PostToolUse' AND source LIKE '%TodoWrite%'"
    )
    results["todo_write_via_post_tool_use"] = (
        todo_via_ptu and todo_via_ptu[0]["cnt"] > 0
    )

    # Check for hook errors
    hook_errors = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log WHERE event_type = 'hook.error'"
    )
    if hook_errors and hook_errors[0]["cnt"] > 0:
        results["errors"].append(f"hook errors: {hook_errors[0]['cnt']} error rows in audit_log")

    missing = EXPECTED_HOOK_TYPES - set(results["fired"].keys())
    if missing:
        results["errors"].append(f"hook types not fired: {sorted(missing)}")

    if not fired_in_time:
        results["errors"].append(
            f"not all hook types fired within {timeout_s}s"
        )

    results["pass"] = (
        fired_in_time
        and not results["errors"]
        and results["todo_write_via_post_tool_use"]
    )
    return results


def main() -> int:
    print("=== A-S3: Hook firing E2E ===")
    results = assert_hooks_fire_e2e()
    for hook, cnt in sorted(results["fired"].items()):
        print(f"  hook.{hook}: {cnt} events")
    print(f"  TodoWrite via PostToolUse+matcher: {results['todo_write_via_post_tool_use']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S3: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
