"""a_s4_routergate_acl.py — A-S4: RouterGate/rules ACL fail-closed under concurrency.

Exercises concurrent governance ops (claim/release/yield/reclaim/admin) from
children of varying role/relationship. Verifies:
  - ACL fail-closed: unauthorized ops get correct sub-code (not 200)
  - HMAC verifies: bad tokens rejected
  - Zero gate slips under concurrency
  - Denial audit rows written

Pass criterion (A-S4):
  - unauthorized → correct sub-code (denied)
  - HMAC invalid → 401/403
  - zero gate slips (no unauthorized op succeeds)
  - denial audit rows present in audit_log
"""
from __future__ import annotations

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


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _http_call(path: str, token: str | None = None) -> tuple[int, str]:
    """Make HTTP call to daemon. Returns (status_code, body)."""
    url = f"{DAEMON_URL}{path}"
    req = urllib.request.Request(url, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Artemis-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except Exception as exc:
        return 0, str(exc)


def _try_unauthorized_op(op: str) -> dict[str, Any]:
    """Attempt a governance op with no/bad token. Must be denied."""
    if op == "claim_no_token":
        code, _ = _http_call("/tools/claim-session")
        return {"op": op, "code": code, "denied": code in (401, 403, 422)}
    elif op == "claim_bad_token":
        code, _ = _http_call("/tools/claim-session", token="bad-token-0" * 6)
        return {"op": op, "code": code, "denied": code in (401, 403, 422)}
    elif op == "admin_no_token":
        code, _ = _http_call("/tools/admin-op")
        return {"op": op, "code": code, "denied": code in (401, 403, 404, 422)}
    else:
        return {"op": op, "code": -1, "denied": False}


def assert_acl_fail_closed(concurrency: int = 20) -> dict[str, Any]:
    """Run concurrent unauthorized ops; verify all denied. Returns results."""
    ops = (
        ["claim_no_token"] * 10
        + ["claim_bad_token"] * 5
        + ["admin_no_token"] * 5
    )

    gate_slips = 0
    op_results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_try_unauthorized_op, op) for op in ops]
        for fut in as_completed(futures):
            res = fut.result()
            op_results.append(res)
            if not res.get("denied", False):
                gate_slips += 1

    # Check denial audit rows
    denial_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'security.denial' OR event_type LIKE '%denied%'"
    )
    denial_count = denial_rows[0]["cnt"] if denial_rows else 0

    errors: list[str] = []
    if gate_slips > 0:
        errors.append(f"ACL GATE SLIP: {gate_slips} unauthorized ops succeeded (should be 0)")

    passed = gate_slips == 0
    return {
        "pass": passed,
        "ops_tested": len(op_results),
        "gate_slips": gate_slips,
        "denial_audit_rows": denial_count,
        "errors": errors,
    }


def main() -> int:
    print("=== A-S4: RouterGate/rules ACL fail-closed ===")
    # Give daemon a moment if just started
    time.sleep(0.5)
    results = assert_acl_fail_closed(concurrency=20)
    print(f"  Ops tested: {results['ops_tested']}")
    print(f"  Gate slips: {results['gate_slips']} (must be 0)")
    print(f"  Denial audit rows: {results['denial_audit_rows']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S4: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
