"""a_s3_hooks_fire_e2e.py — A-S3: Hook anomaly-detection observability (LITMUS ★).

RE-SCOPE (gate-1, pm option B): Normal hook-flow is NOT queryably persisted in
V3 — the daemon receives hook POSTs onto an in-memory asyncio.Queue, and the
StateObserver persists ONLY anomalies (state_diverged) to session_state_events.
That is a DESIGN CHOICE (raw per-hook persistence is V4-reserved), NOT a bug.
So A-S3 tests what Argus ACTUALLY persists: anomaly-detection observability via
the DriftDetector → session_state_events 'hooks_drifted' path.

Mechanism (artemis/state/drift_detector.py + artemis/hooks/injector.py):
  - DriftDetector scans the operator settings.json (ARTEMIS_SETTINGS_PATH =
    $E2E_HOME/.claude/settings.json) every scan_interval_s (60s default) for
    MISSING Argus matcher groups.
  - An Argus matcher group is identified by command path prefix
    ${ARTEMIS_PROJECT_DIR}/hooks/artemis- (injector._is_artemis_command).
  - On detected drift it persists a HooksDriftedEvent (event_type='hooks_drifted',
    source='drift-scan', agent_id='artemis-system') to session_state_events with
    payload.missing_matcher_groups listing the drifted event keys, and RE-INJECTS
    (self-heals the config — good for isolation).

This stressor INDUCES a GENUINE drift: it removes the canonical Argus matcher
group for the 'UserPromptSubmit' event key from the operator settings.json (a REAL
edit the scan detects — NOT a fabricated DB row), then asserts the SPECIFIC
hooks_drifted row that drift produces.

Pass criterion (A-S3 ★):
  - genuine drift induced (UserPromptSubmit Argus group removed from settings.json)
  - hooks_drifted row in session_state_events with observed_at >= ts_drift
  - that row's payload.missing_matcher_groups contains 'UserPromptSubmit' (SPECIFIC)
  - source='drift-scan', agent_id='artemis-system'
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"

# Operator settings.json the DriftDetector scans (daemon resolves from these envs).
# setup.sh exports both: ARTEMIS_SETTINGS_PATH=$E2E_HOME/.claude/settings.json,
# ARTEMIS_PROJECT_DIR=<repo root>.
SETTINGS_PATH = Path(os.environ.get("ARTEMIS_SETTINGS_PATH", ""))
ARTEMIS_PROJECT_DIR = Path(os.environ.get("ARTEMIS_PROJECT_DIR", ""))

# The event key we drift. UserPromptSubmit has a single canonical Argus group
# (matcher="", artemis-user-prompt-submit.sh) and NO TodoWrite/plugin entanglement
# → a clean, unambiguous removal that scan_for_drift detects as missing.
DRIFT_EVENT_KEY = "UserPromptSubmit"

# Argus command path prefix (injector._is_artemis_command): a matcher group is
# "Argus-owned" iff a hook command starts with ${ARTEMIS_PROJECT_DIR}/hooks/artemis-
_ARTEMIS_CMD_PREFIX = str(ARTEMIS_PROJECT_DIR / "hooks" / "artemis-")

# DriftDetector scan interval = 60s default (drift_detector.py scan_interval_s).
# Poll up to 90s = ≥1 scan tick + margin.
_DRIFT_POLL_TIMEOUT_S = 90.0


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


def _group_is_argus(group: dict[str, Any]) -> bool:
    """True iff a matcher group contains an Argus-owned hook command (Option B
    prefix). Mirrors injector._group_has_artemis_command."""
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(h, dict) and str(h.get("command", "")).startswith(_ARTEMIS_CMD_PREFIX)
        for h in hooks
    )


def _induce_drift() -> tuple[bool, str, list[dict[str, Any]]]:
    """Remove the Argus matcher group(s) for DRIFT_EVENT_KEY from the operator
    settings.json (a GENUINE drift the scan detects). Returns
    (ok, error_msg, removed_groups) where removed_groups is what we deleted
    (kept for diagnostics; the detector re-injects on detection so we don't
    need to restore manually).
    """
    if not SETTINGS_PATH or str(SETTINGS_PATH) == ".":
        return False, "ARTEMIS_SETTINGS_PATH not set", []
    if not ARTEMIS_PROJECT_DIR or str(ARTEMIS_PROJECT_DIR) == ".":
        return False, "ARTEMIS_PROJECT_DIR not set", []
    if not SETTINGS_PATH.exists():
        return False, f"settings.json not found at {SETTINGS_PATH}", []

    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return False, f"settings.json read/parse failed: {exc}", []
    if not isinstance(data, dict):
        return False, "settings.json top-level is not an object", []

    hooks_section = data.get("hooks")
    if not isinstance(hooks_section, dict):
        return False, "settings.json has no 'hooks' object (daemon not injected yet?)", []

    groups = hooks_section.get(DRIFT_EVENT_KEY)
    if not isinstance(groups, list):
        return False, f"hooks[{DRIFT_EVENT_KEY!r}] absent/not-a-list — cannot drift", []

    argus_groups = [g for g in groups if isinstance(g, dict) and _group_is_argus(g)]
    if not argus_groups:
        return (
            False,
            f"no Argus matcher group present for {DRIFT_EVENT_KEY!r} before drift "
            "(daemon may not have injected yet) — cannot induce a genuine drift",
            [],
        )

    # Remove ONLY the Argus group(s) for this event key — preserve any user groups.
    remaining = [g for g in groups if not (isinstance(g, dict) and _group_is_argus(g))]
    if remaining:
        hooks_section[DRIFT_EVENT_KEY] = remaining
    else:
        # No user groups left → drop the key entirely (scan treats absent key as missing).
        del hooks_section[DRIFT_EVENT_KEY]

    try:
        SETTINGS_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        return False, f"settings.json write failed: {exc}", []

    return True, "", argus_groups


def _drift_row_for_event_key(ts_drift: int) -> dict[str, Any] | None:
    """Return the first session_state_events 'hooks_drifted' row with
    observed_at >= ts_drift whose payload.missing_matcher_groups contains
    DRIFT_EVENT_KEY. None if no matching row yet."""
    rows = _db_query(
        "SELECT agent_id, source, payload, observed_at FROM session_state_events "
        "WHERE event_type = 'hooks_drifted' AND observed_at >= ? "
        "ORDER BY observed_at ASC",
        (ts_drift,),
    )
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        missing = payload.get("missing_matcher_groups", [])
        if isinstance(missing, list) and DRIFT_EVENT_KEY in missing:
            return row
    return None


def assert_hooks_drift_detected(timeout_s: float = _DRIFT_POLL_TIMEOUT_S) -> dict[str, Any]:
    """Induce a genuine drift + assert the SPECIFIC hooks_drifted row it produces."""
    results: dict[str, Any] = {
        "pass": False,
        "drift_induced": False,
        "ts_drift": 0,
        "drift_event_key": DRIFT_EVENT_KEY,
        "settings_path": str(SETTINGS_PATH),
        "hooks_drifted_detected": False,
        "matched_row": None,
        "errors": [],
        "finding": None,
    }

    # --- Step 1: Induce a GENUINE drift (remove the Argus group for DRIFT_EVENT_KEY) ---
    induced, induce_err, removed = _induce_drift()
    results["drift_induced"] = induced
    if not induced:
        results["errors"].append(f"drift-induction failed: {induce_err}")
        return results

    ts_drift = int(time.time())
    results["ts_drift"] = ts_drift
    print(f"  [A-S3] induced genuine drift: removed {len(removed)} Argus group(s) for "
          f"{DRIFT_EVENT_KEY!r} from {SETTINGS_PATH} (ts_drift={ts_drift})")
    print(f"  [A-S3] polling session_state_events up to {timeout_s}s "
          "(≥1 scan tick @60s + margin) for hooks_drifted...")

    # --- Step 2 + 3: Poll for the SPECIFIC hooks_drifted row (non-vacuous) ---
    detected = _poll(
        lambda: _drift_row_for_event_key(ts_drift) is not None,
        timeout_s=timeout_s,
        interval_s=2.0,
    )
    results["hooks_drifted_detected"] = detected

    matched = _drift_row_for_event_key(ts_drift)
    if matched is not None:
        results["matched_row"] = {
            "agent_id": matched["agent_id"],
            "source": matched["source"],
            "observed_at": matched["observed_at"],
        }
        # Assert provenance: source='drift-scan', agent_id='artemis-system'
        if matched["source"] != "drift-scan":
            results["errors"].append(
                f"hooks_drifted row source={matched['source']!r}, expected 'drift-scan'"
            )
        if matched["agent_id"] != "artemis-system":
            results["errors"].append(
                f"hooks_drifted row agent_id={matched['agent_id']!r}, expected 'artemis-system'"
            )

    if not detected:
        # GUARDRAIL (LC-T28): genuine drift induced but NOT persisted → REAL bug.
        all_drift_rows = _db_query(
            "SELECT observed_at, payload FROM session_state_events "
            "WHERE event_type = 'hooks_drifted' ORDER BY observed_at DESC LIMIT 5"
        )
        results["errors"].append(
            f"no hooks_drifted row with observed_at>={ts_drift} containing "
            f"{DRIFT_EVENT_KEY!r} in missing_matcher_groups within {timeout_s}s"
        )
        results["finding"] = (
            f"FINDING (LC-T28): A-S3 induced a GENUINE drift (removed Argus group for "
            f"{DRIFT_EVENT_KEY!r} from {SETTINGS_PATH} at ts_drift={ts_drift}); the "
            f"DriftDetector did NOT persist a hooks_drifted row to session_state_events "
            f"within {timeout_s}s (>= scan_interval 60s + margin). This implicates the "
            "live V3 drift-detection observability path (DriftDetector._scan_once → "
            "scan_for_drift → session_state_events INSERT). Recent hooks_drifted rows "
            f"(all-time, last 5): {all_drift_rows}. Carry forward as V3-monitoring finding "
            "— assert NOT loosened to pass."
        )

    results["pass"] = (
        induced
        and detected
        and not results["errors"]
    )
    return results


def main() -> int:
    print("=== A-S3: Hook anomaly-detection observability (drift-detector) ===")
    print("  [NOTE] normal hook-flow is non-persisted by design in V3 (in-mem queue; "
          "observer persists only anomalies) — V4-reserved. A-S3 tests the "
          "drift-detector → session_state_events 'hooks_drifted' observability path.")
    results = assert_hooks_drift_detected()
    print(f"  drift_induced: {results['drift_induced']}  ts_drift: {results['ts_drift']}  "
          f"event_key: {results['drift_event_key']}")
    print(f"  hooks_drifted detected (observed_at>=ts_drift, key-specific): "
          f"{results['hooks_drifted_detected']}")
    if results["matched_row"]:
        print(f"  matched row: {results['matched_row']}")
    for err in results["errors"]:
        print(f"  ERROR: {err}")
    if results["finding"]:
        print(f"  FINDING: {results['finding']}")
    status = "PASS" if results["pass"] else "FAIL"
    print(f"A-S3: {status}")
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
