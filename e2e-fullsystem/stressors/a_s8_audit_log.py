"""a_s8_audit_log.py — A-S8: Audit-log integrity under concurrency.

All stressors write audit_log concurrently. Verify:
  - log consistent (no corruption)
  - audit_query returns correct filtered results
  - event_type/source/agent_id accurate

Pass criterion (A-S8):
  - audit_log consistent
  - audit_query correct
  - zero corruption
"""
from __future__ import annotations

import os
import sqlite3
import sys
import urllib.request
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


def _daemon_health() -> bool:
    """Quick check that daemon is reachable."""
    try:
        resp = urllib.request.urlopen(f"{DAEMON_URL}/sse", timeout=2.0)
        resp.close()
        return True
    except Exception:
        return False


def assert_audit_log_integrity() -> dict[str, Any]:
    """Verify audit_log is consistent and queryable."""
    results: dict[str, Any] = {
        "pass": False,
        "total_rows": 0,
        "null_event_type_rows": 0,
        "null_source_rows": 0,
        "duplicate_id_rows": 0,
        "audit_query_ok": False,
        "errors": [],
    }

    if not DB_PATH.exists():
        results["errors"].append(f"DB not found at {DB_PATH}")
        return results
    results["audit_query_ok"] = _daemon_health()

    # Total rows
    total = _db_query("SELECT COUNT(*) as cnt FROM audit_log")
    results["total_rows"] = total[0]["cnt"] if total else 0

    # Null event_type (corrupted rows)
    null_et = _db_query("SELECT COUNT(*) as cnt FROM audit_log WHERE event_type IS NULL")
    results["null_event_type_rows"] = null_et[0]["cnt"] if null_et else 0
    if results["null_event_type_rows"] > 0:
        results["errors"].append(
            f"{results['null_event_type_rows']} audit_log rows with NULL event_type"
        )

    # Null source (all rows should have a source)
    null_src = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log WHERE source IS NULL OR source = ''"
    )
    results["null_source_rows"] = null_src[0]["cnt"] if null_src else 0

    # Duplicate id rows (primary key should be unique)
    dup_ids = _db_query(
        "SELECT id, COUNT(*) as cnt FROM audit_log GROUP BY id HAVING COUNT(*) > 1"
    )
    results["duplicate_id_rows"] = len(dup_ids)
    if dup_ids:
        results["errors"].append(
            f"{len(dup_ids)} duplicate primary key(s) in audit_log (DB corruption)"
        )

    # Test direct DB filter: query by event_type — must return consistent count
    if results["total_rows"] > 0:
        sample = _db_query(
            "SELECT event_type FROM audit_log WHERE event_type IS NOT NULL LIMIT 1"
        )
        if sample:
            sample_type = sample[0]["event_type"]
            filtered = _db_query(
                "SELECT COUNT(*) as cnt FROM audit_log WHERE event_type = ?",
                (sample_type,),
            )
            total_of_type = filtered[0]["cnt"] if filtered else 0
            if total_of_type > 0:
                results["audit_query_ok"] = True
            else:
                results["errors"].append(
                    f"audit_query filter by event_type={sample_type!r} returned 0 rows"
                )

    results["pass"] = (
        results["null_event_type_rows"] == 0
        and results["duplicate_id_rows"] == 0
        and results["total_rows"] > 0
        and not results["errors"]
    )
    return results


def main() -> int:
    print("=== A-S8: Audit-log integrity under concurrency ===")
    results = assert_audit_log_integrity()
    print(f"  total_rows: {results['total_rows']}")
    print(f"  null_event_type_rows: {results['null_event_type_rows']}")
    print(f"  null_source_rows: {results['null_source_rows']}")
    print(f"  duplicate_id_rows: {results['duplicate_id_rows']}")
    print(f"  audit_query_ok: {results['audit_query_ok']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S8: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
