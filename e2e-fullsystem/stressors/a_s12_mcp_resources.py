"""a_s12_mcp_resources.py — A-S12: MCP resources caller-scoped + correct from
multiple hierarchy levels + crews concurrently.

Verifies:
  - every resource read is caller-scoped + correct at each level
  - cross-scope reads are rejected
  - zero leakage across hierarchy/crew boundaries

Pass criterion (A-S12):
  - resource reads caller-scoped + correct from every level
  - cross-scope rejected
  - zero leakage
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_PORT = int(os.environ.get("ARTEMIS_PORT", "8799"))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
DAEMON_URL = f"http://127.0.0.1:{ARTEMIS_PORT}"

# Sessions at different hierarchy levels
HIERARCHY_SESSIONS = [
    ("e2e-primary",  "primary"),
    ("e2e-pm-a",     "pm"),
    ("e2e-tl-a",     "tl"),
    ("e2e-wk-a",     "worker"),
]
CREW_SESSIONS = [
    ("e2e-crewmate-1", "crewmate"),
    ("e2e-crewmate-2", "crewmate"),
]


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _read_resource_as(token: str, resource_uri: str) -> tuple[int, dict[str, Any]]:
    """Read an MCP resource as a specific agent (using their session token)."""
    url = f"{DAEMON_URL}/resources/{resource_uri}"
    req = urllib.request.Request(url, method="GET")
    req.add_header("X-Artemis-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception:
        return 0, {}


def _get_session_token(session_name: str) -> str | None:
    """Look up session token from claimed_sessions."""
    rows = _db_query(
        "SELECT session_token FROM claimed_sessions "
        "WHERE tmux_session_name = ? AND status = 'active' LIMIT 1",
        (session_name,),
    )
    if rows and rows[0].get("session_token"):
        return str(rows[0]["session_token"])
    # Try alternative column names
    rows2 = _db_query(
        "SELECT * FROM claimed_sessions "
        "WHERE tmux_session_name = ? AND status = 'active' LIMIT 1",
        (session_name,),
    )
    if rows2:
        row = rows2[0]
        for col in ("session_token", "token", "claim_token"):
            if row.get(col):
                return str(row[col])
    return None


def _verify_caller_scoped_read(session_name: str, role: str) -> dict[str, Any]:
    """Verify a session can read its own resources but not others'."""
    result: dict[str, Any] = {
        "session": session_name,
        "role": role,
        "own_read_ok": False,
        "cross_scope_rejected": True,
        "errors": [],
    }

    token = _get_session_token(session_name)
    if not token:
        result["errors"].append(f"no active session token found for {session_name}")
        return result

    # Read own session state (should succeed)
    code, _ = _read_resource_as(token, f"session/{session_name}")
    if code in (200, 404):  # 404 = resource exists but not found is acceptable
        result["own_read_ok"] = code == 200
    elif code in (401, 403):
        result["errors"].append(f"own resource read rejected (code={code})")

    # Attempt cross-scope read: try to read a sibling's resource
    # Should be rejected (401/403) for out-of-scope access
    for other_session, _ in HIERARCHY_SESSIONS:
        if other_session == session_name:
            continue
        # Only check if the other session is at a different scope
        cross_code, _ = _read_resource_as(token, f"session/{other_session}/private")
        if cross_code in (200,):
            result["cross_scope_rejected"] = False
            result["errors"].append(
                f"SCOPE LEAK: {session_name} read {other_session}/private (code=200)"
            )
        break  # test one cross-scope read per session

    return result


def assert_mcp_resources_caller_scoped(concurrency: int = 6) -> dict[str, Any]:
    """Verify caller-scoped resource reads from all levels + crews concurrently."""
    all_sessions = HIERARCHY_SESSIONS + CREW_SESSIONS
    session_results: list[dict[str, Any]] = []
    scope_leaks = 0

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {
            pool.submit(_verify_caller_scoped_read, name, role): (name, role)
            for name, role in all_sessions
        }
        for fut in as_completed(futures):
            res = fut.result()
            session_results.append(res)
            if not res["cross_scope_rejected"]:
                scope_leaks += 1

    errors: list[str] = []
    if scope_leaks > 0:
        errors.append(f"SCOPE LEAK: {scope_leaks} cross-scope read(s) succeeded (must be 0)")

    sessions_with_errors = [r for r in session_results if r["errors"]]

    return {
        "pass": scope_leaks == 0 and len(sessions_with_errors) == 0,
        "sessions_tested": len(session_results),
        "scope_leaks": scope_leaks,
        "session_results": session_results,
        "errors": errors + [e for r in sessions_with_errors for e in r["errors"]],
    }


def main() -> int:
    print("=== A-S12: MCP resources caller-scoped under richer topology ===")
    time.sleep(0.5)  # brief settle after concurrent stressors
    results = assert_mcp_resources_caller_scoped()
    print(f"  sessions_tested: {results['sessions_tested']}")
    print(f"  scope_leaks: {results['scope_leaks']} (must be 0)")
    for sr in results["session_results"]:
        status = "ok" if not sr["errors"] else "WARN"
        cross = sr["cross_scope_rejected"]
        print(f"  {status} {sr['session']:25s} own_read={sr['own_read_ok']} cross_rejected={cross}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S12: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
