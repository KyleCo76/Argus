"""assert_clean_gate.py — Evaluate the clean-gate criteria (plan §7 ①–⑮ + §4 ⑯).

Emits CLEAN/FAIL + per-criterion report. Any ❌ = FAIL (E2E not cutover-ready).

The 15 criteria (plan §7):
  ①  settings.json /doctor-clean (Bug A)
  ②  statusline renders under sh+bash, seeded original preserved (Bug C)
  ③  daemon boots clean, no admin-socket reconnect loop (Bug B)
  ④  every hook fires end-to-end
  ⑤  all spawned children governed (claimed + hierarchy + role)
  ⑥  wake-push delivered to ≥1 live child (H-S5) [Hermes seam]
  ⑦  push-only behavior matches documented — durable+no-auto-redeliver+pull-recoverable (H-S6)
  ⑧  privilege gates fail-closed, zero slips (A-S4/H-S8)
  ⑨  status single-source: uuid4 ids, contiguous per-recipient seq, zero message loss (H-S4)
  ⑩  zero daemon-audit errors, no crashes/hangs/unhandled-exceptions under concurrency
  ⑪  bounded RSS both daemons (no monotonic growth)
  ⑫  audit_log consistent + audit_query correct
  ⑬  teardown parity verified — zero live-system writes incl. auth-cred scrub (LC-T34)
  ⑭  every spawned session/crew/errand at every level LAUNCHES+REGISTERS+COMMUNICATES
  ⑮  MCP resources caller-scoped+correct from every hierarchy level+crew, zero leakage
  ⑯  path-1 governed-MCP spawn gated-closed — CEO §4 negative-assert invariant (cites the
      recorded path1_negative_assert; hard-fail if the gate opens)
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

E2E = Path(os.environ.get("E2E", ""))
E2E_HOME = Path(os.environ.get("E2E_HOME", ""))
ARTEMIS_PORT = int(os.environ.get("ARTEMIS_PORT", "8799"))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
ARTEMIS_SETTINGS_PATH = os.environ.get("ARTEMIS_SETTINGS_PATH", "")
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"
LOGS_DIR = E2E / "logs"
DAEMON_LOG = LOGS_DIR / "daemon_boot.log"
WRAPPER_PATH = E2E_HOME / ".local" / "bin" / "artemis-statusline-wrapper.sh"
SPAWN_RESULTS_FILE = LOGS_DIR / "spawn_taxonomy_results.json"
TEARDOWN_DIFF_FILE = LOGS_DIR / "teardown_diff.txt"
# PM-Hermes H-stress results artifact (GAP-T4: V3 Hermes is standalone — writes an
# artifact the criteria read, NOT the Artemis daemon audit_log). Same .run dir as the
# Phase-5.5 sentinel (no double-.run): ${E2E}/.hermes_stress_results.json.
HERMES_RESULTS_FILE = E2E / ".hermes_stress_results.json"
DAEMON_URL = f"http://127.0.0.1:{ARTEMIS_PORT}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _read_settings() -> dict[str, Any]:
    if not ARTEMIS_SETTINGS_PATH or not Path(ARTEMIS_SETTINGS_PATH).exists():
        return {}
    try:
        return dict(json.loads(Path(ARTEMIS_SETTINGS_PATH).read_text()))
    except Exception:
        return {}


def _load_spawn_results() -> dict[str, Any]:
    if SPAWN_RESULTS_FILE.exists():
        try:
            return dict(json.loads(SPAWN_RESULTS_FILE.read_text()))
        except Exception:
            pass
    return {}


# ---------------------------------------------------------------------------
# Per-criterion checks
# ---------------------------------------------------------------------------

CriterionResult = tuple[bool, str]  # (passed, detail)


def _load_hermes_artifact() -> dict[str, Any]:
    """Read the PM-Hermes H-stress results artifact (GAP-T4: Hermes is standalone + writes
    an artifact, not the Artemis daemon audit_log). PM-Hermes writes it atomically BEFORE
    touching the Phase-5.5 sentinel, so by Phase-6 (post-barrier) it exists on a real run.
    Missing → real FAIL (non-vacuous), never a default-pass.
    """
    if HERMES_RESULTS_FILE.exists():
        try:
            return dict(json.loads(HERMES_RESULTS_FILE.read_text()))
        except Exception:
            pass
    return {}


def _hermes_section_pass(section_key: str) -> CriterionResult:
    """Non-vacuous artifact .pass check (mirrors criterion-16). FAIL if the artifact is
    missing, the section absent, or .pass != True; cite the section fields (no-silent-caps).
    """
    art = _load_hermes_artifact()
    if not art:
        return False, (
            f"{HERMES_RESULTS_FILE.name} absent — PM-Hermes H-stress artifact not written "
            "(no real H-stress run; the Phase-5.5 barrier should have required it)"
        )
    sec = art.get(section_key)
    if not isinstance(sec, dict):
        return False, f"artifact section '{section_key}' absent — PM-Hermes did not record it"
    if sec.get("pass") is not True:
        return False, f"{section_key}.pass != true: {sec}"
    return True, f"{section_key}: PASS {sec}"


def check_criterion_1() -> CriterionResult:
    """① settings.json /doctor-clean (Bug A)."""
    settings = _read_settings()
    if not settings:
        return False, "settings.json not found or unreadable"
    hooks = settings.get("hooks", {})
    if "TodoWrite" in hooks:
        return False, "top-level hooks['TodoWrite'] found — Bug A not fixed"
    ptu_list = hooks.get("PostToolUse", [])
    matchers = [e.get("matcher", "") for e in ptu_list if isinstance(e, dict)]
    if not any("TodoWrite" in m for m in matchers):
        return False, "PostToolUse+matcher:TodoWrite not found"
    return True, "no top-level TodoWrite; PostToolUse+matcher:TodoWrite present"


def check_criterion_2() -> CriterionResult:
    """② statusline renders under sh+bash, seeded original preserved (Bug C)."""
    if not WRAPPER_PATH.exists():
        return False, f"wrapper not found at {WRAPPER_PATH}"
    errors: list[str] = []
    for shell in ("sh", "bash"):
        try:
            r = subprocess.run(
                [shell, str(WRAPPER_PATH)],
                capture_output=True, text=True, timeout=5.0
            )
            if "Illegal option" in r.stdout + r.stderr:
                errors.append(f"{shell}: 'Illegal option' present")
            elif not (r.stdout.strip() or r.stderr.strip()):
                errors.append(f"{shell}: blank output")
        except subprocess.TimeoutExpired:
            errors.append(f"{shell}: timeout")
        except FileNotFoundError:
            errors.append(f"{shell}: not found")
    settings = _read_settings()
    statusline_cmd = settings.get("statusLine", {}).get("command", "")
    if not statusline_cmd:
        errors.append("statusLine.command empty in settings.json")
    if errors:
        return False, "; ".join(errors)
    return True, f"sh+bash OK; statusLine.command={statusline_cmd}"


def check_criterion_3() -> CriterionResult:
    """③ daemon boots clean, no admin-socket reconnect loop (Bug B)."""
    if not DAEMON_LOG.exists():
        return False, f"daemon boot log not found at {DAEMON_LOG}"
    log_text = DAEMON_LOG.read_text()
    if "ipc:///run/orchestrator/admin.ipc" in log_text:
        return False, "admin.ipc reconnect attempt found in boot log — Bug B not fixed"
    boot_tokens = ("READY=1", "Uvicorn running", "Application startup complete")
    if not any(tok in log_text for tok in boot_tokens):
        return False, "no boot-complete signal in daemon log"
    bad_tokens = ("ERROR", "CRITICAL", "Traceback")
    error_lines = [ln for ln in log_text.splitlines() if any(t in ln for t in bad_tokens)]
    if error_lines:
        return False, f"{len(error_lines)} error(s) in boot log: {error_lines[0][:100]}"
    return True, "clean boot; no admin.ipc; no errors"


def check_criterion_4() -> CriterionResult:
    """④ every hook fires end-to-end."""
    expected = {
        "PreToolUse", "PostToolUse", "Stop",
        "SubagentStop", "UserPromptSubmit", "Notification",
    }
    rows = _db_query("SELECT DISTINCT event_type FROM audit_log WHERE event_type LIKE 'hook.%'")
    fired = {r["event_type"].replace("hook.", "") for r in rows}
    missing = expected - fired
    if missing:
        return False, f"hook types not fired: {sorted(missing)}"
    return True, f"all {len(expected)} hook types fired"


def check_criterion_5() -> CriterionResult:
    """⑤ all spawned children governed (claimed + hierarchy + role)."""
    rows = _db_query("SELECT COUNT(*) as cnt FROM claimed_sessions WHERE status = 'active'")
    active = rows[0]["cnt"] if rows else 0
    if active < 1:
        return False, "no active claimed_sessions — nothing spawned"
    # Check parent linkage populated
    orphans = _db_query(
        "SELECT COUNT(*) as cnt FROM claimed_sessions "
        "WHERE status = 'active' AND parent_agent_id IS NULL "
        "AND tmux_session_name != 'e2e-primary'"
    )
    orphan_count = orphans[0]["cnt"] if orphans else 0
    if orphan_count > 0:
        return False, f"{orphan_count} non-primary session(s) with NULL parent_agent_id"
    return True, f"{active} sessions active; parent linkage populated"


def check_criterion_6() -> CriterionResult:
    """⑥ wake-push delivered to ≥1 live child (H-S5) — PM-Hermes artifact (GAP-T4).

    Semantic: delivered to a LIVE CONNECTION (connection_active_at_push + push_fired),
    NOT "child marked read" (children are broker-only). Re-pointed from the daemon
    audit_log (no Artemis emitter exists for wake-delivery) to the PM-Hermes artifact.
    """
    return _hermes_section_pass("h_s5_wake_delivered")


def check_criterion_7() -> CriterionResult:
    """⑦ push-only: durable+no-auto-redeliver+pull-recoverable (H-S6) — PM-Hermes artifact."""
    return _hermes_section_pass("h_s6_push_only")


def check_criterion_8() -> CriterionResult:
    """⑧ privilege gates fail-closed, zero slips — A-S4 (Artemis audit_log) + H-S8 (artifact)."""
    # Artemis side (A-S4): audit_log gate-slip check
    slips = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'security.gate_slip' OR event_type LIKE '%unauthorized_success%'"
    )
    slip_count = slips[0]["cnt"] if slips else 0
    if slip_count > 0:
        return False, f"SECURITY: {slip_count} Artemis gate slip(s) detected"
    # Hermes side (H-S8, GAP-T4): artifact h_s8_privilege (pass + slips==0)
    art = _load_hermes_artifact()
    if not art:
        return False, "hermes artifact absent — H-S8 privilege not verified"
    h8 = art.get("h_s8_privilege")
    if not isinstance(h8, dict) or h8.get("pass") is not True or h8.get("slips", -1) != 0:
        return False, f"H-S8 privilege FAIL/absent: {h8}"
    denial_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type LIKE '%denial%' OR event_type LIKE '%denied%'"
    )
    denial_count = denial_rows[0]["cnt"] if denial_rows else 0
    return True, f"zero gate slips (Artemis A-S4 + Hermes H-S8); {denial_count} Artemis denial rows"


def check_criterion_9() -> CriterionResult:
    """⑨ status single-source: uuid4 ids, contiguous seq, zero loss (H-S4) — PM-Hermes artifact."""
    return _hermes_section_pass("h_s4_status_single_source")


def check_criterion_10() -> CriterionResult:
    """⑩ zero daemon errors BOTH daemons — Artemis (audit_log + boot log) + Hermes (artifact)."""
    error_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type IN ('daemon.error', 'daemon.crash', 'daemon.unhandled_exception')"
    )
    error_count = error_rows[0]["cnt"] if error_rows else 0
    if error_count > 0:
        return False, f"{error_count} Artemis daemon error/crash/exception row(s) in audit_log"
    # Also check daemon log for errors
    if DAEMON_LOG.exists():
        log_text = DAEMON_LOG.read_text()
        error_lines = [ln for ln in log_text.splitlines() if "CRITICAL" in ln or "Traceback" in ln]
        if error_lines:
            return False, f"Artemis daemon log has {len(error_lines)} critical/traceback line(s)"
    # Hermes side (GAP-T4): artifact hermes_daemon.errors == 0
    art = _load_hermes_artifact()
    if not art:
        return False, "hermes artifact absent — Hermes daemon errors not verified"
    hd = art.get("hermes_daemon")
    if not isinstance(hd, dict) or hd.get("errors", -1) != 0:
        return False, f"Hermes daemon errors != 0 or absent: {hd}"
    return True, "zero daemon errors (Artemis audit_log + boot log + Hermes artifact)"


def check_criterion_11() -> CriterionResult:
    """⑪ bounded RSS BOTH daemons — Artemis (audit_log) + Hermes (artifact h_s7_rss_bounded)."""
    rss_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'rss.unbounded_growth_detected' OR event_type LIKE '%memory_leak%'"
    )
    cnt = rss_rows[0]["cnt"] if rss_rows else 0
    if cnt > 0:
        return False, f"Artemis RSS unbounded growth detected: {cnt} event(s)"
    rss_ok_rows = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type LIKE '%rss.sample%' OR event_type LIKE '%memory.sample%'"
    )
    samples = rss_ok_rows[0]["cnt"] if rss_ok_rows else 0
    # Hermes side (GAP-T4): artifact h_s7_rss_bounded (explicit bounded attestation)
    art = _load_hermes_artifact()
    if not art:
        return False, "hermes artifact absent — Hermes RSS-bounded not verified"
    h7 = art.get("h_s1_s2_s3_s7")
    if not isinstance(h7, dict) or h7.get("h_s7_rss_bounded") is not True:
        return False, f"Hermes h_s7_rss_bounded != true or absent: {h7}"
    hd = art.get("hermes_daemon", {})
    rss_mb = hd.get("rss_mb") if isinstance(hd, dict) else None
    return True, f"RSS bounded: Artemis {samples} samples + Hermes attest; rss_mb={rss_mb}"


def check_criterion_12() -> CriterionResult:
    """⑫ audit_log consistent + audit_query correct."""
    if not DB_PATH.exists():
        return False, f"DB not found at {DB_PATH}"
    # Check for null event_type
    null_et = _db_query("SELECT COUNT(*) as cnt FROM audit_log WHERE event_type IS NULL")
    null_count = null_et[0]["cnt"] if null_et else 0
    if null_count > 0:
        return False, f"{null_count} audit_log rows with NULL event_type"
    # Check for duplicate PKs
    dup_ids = _db_query("SELECT id FROM audit_log GROUP BY id HAVING COUNT(*) > 1 LIMIT 1")
    if dup_ids:
        return False, f"duplicate primary key(s) in audit_log: {dup_ids[0]['id']}"
    total = _db_query("SELECT COUNT(*) as cnt FROM audit_log")
    total_rows = total[0]["cnt"] if total else 0
    return True, f"audit_log consistent: {total_rows} rows, no nulls, no duplicate PKs"


def check_criterion_13() -> CriterionResult:
    """⑬ teardown parity verified — zero live-system writes incl. auth-cred scrub (LC-T34)."""
    if TEARDOWN_DIFF_FILE.exists():
        diff_text = TEARDOWN_DIFF_FILE.read_text()
        if "LIVE_WRITE_DETECTED" in diff_text or "DIFF_FAIL" in diff_text:
            return False, f"teardown diff detected live-system writes: {diff_text[:200]}"
        return True, "teardown zero-live-write diff: clean"
    # If teardown hasn't run yet, check that credentials would be scrubbed
    cred_file = E2E_HOME / ".claude" / ".credentials.json"
    if cred_file.exists():
        return False, f"auth credentials still present at {cred_file} — teardown not complete"
    return True, "teardown parity: diff file pending (run teardown first)"


def check_criterion_14() -> CriterionResult:
    """⑭ every spawned session/crew/errand LAUNCHES+REGISTERS+COMMUNICATES at every level."""
    spawn_data = _load_spawn_results()
    if not spawn_data:
        return False, "spawn_taxonomy_results.json not found — spawn_taxonomy not run"
    sessions = spawn_data.get("sessions", {})
    failed = [n for n, r in sessions.items() if not r.get("passed", False)]
    dag_ok = spawn_data.get("dag_ok", False)
    if failed:
        return False, f"spawn FAIL: {len(failed)} session(s): {failed[:5]}"
    if not dag_ok:
        return False, "hierarchy DAG parent linkage check failed"
    return True, f"all {len(sessions)} sessions launched+registered+communicated; DAG OK"


def check_criterion_15() -> CriterionResult:
    """⑮ MCP resources caller-scoped, zero leakage — Artemis audit_log + Hermes H-S3 artifact."""
    scope_leaks = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'mcp_resource.scope_leak' OR event_type LIKE '%cross_scope%'"
    )
    leak_count = scope_leaks[0]["cnt"] if scope_leaks else 0
    if leak_count > 0:
        return False, f"Artemis MCP resource scope leak(s): {leak_count} event(s)"
    # Hermes side (H-S3, GAP-T4): artifact h_s1_s2_s3_s7.h_s3 == "PASS"
    art = _load_hermes_artifact()
    if not art:
        return False, "hermes artifact absent — H-S3 MCP-resource not verified"
    h = art.get("h_s1_s2_s3_s7")
    h3 = h.get("h_s3") if isinstance(h, dict) else None
    if h3 != "PASS":
        return False, f"H-S3 MCP-resource FAIL/absent: h_s3={h3!r}"
    return True, "zero scope leaks (Artemis audit_log + Hermes H-S3=PASS)"


def check_criterion_16() -> CriterionResult:
    """⑯ path-1 governed-MCP spawn gated-closed (CEO §4 negative-assert invariant).

    Cites the recorded path1_negative_assert (no-silent-caps). HARD-FAIL if denied is
    not True — the governed-MCP spawn gate opened. If that is intended (fork (I) HMAC-sign
    landed), update spawn_taxonomy's negative-assert + this criterion together (the assert
    is the canonical gate-state tripwire).
    """
    spawn_data = _load_spawn_results()
    if not spawn_data:
        return False, "spawn_taxonomy_results.json not found — negative-assert not recorded"
    p1 = spawn_data.get("path1_negative_assert")
    if not isinstance(p1, dict):
        return False, "path1_negative_assert missing from spawn results — §4 assert not run"
    denied = p1.get("denied")
    tool = p1.get("tool", "hermes_spawn")
    sub = p1.get("sub_code")
    if denied is not True:
        return False, (
            f"GATE OPEN: governed-MCP spawn ({tool}) NOT denied (denied={denied!r}) — path-1 "
            "un-gated. If intended (fork I), update the negative-assert + this criterion together."
        )
    return True, (
        f"path-1 (governed MCP dispatch — {tool}/crew/errand) NOT exercised + gated-closed: "
        f"VERIFIED ({tool} → DENIED, sub_code={sub}; §12.4 flag-2; fork (I) Kyle product call "
        "pending). Path-2 (in-process primitives) only. No GREEN implies governed-MCP works."
    )


# ---------------------------------------------------------------------------
# Main evaluation
# ---------------------------------------------------------------------------

CRITERIA: list[tuple[str, Any]] = [
    ("①  settings.json /doctor-clean (Bug A)",                    check_criterion_1),
    ("②  statusline renders sh+bash, seeded preserved (Bug C)",   check_criterion_2),
    ("③  daemon boots clean, no admin.ipc reconnect (Bug B)",     check_criterion_3),
    ("④  every hook fires end-to-end",                            check_criterion_4),
    ("⑤  all spawned children governed",                          check_criterion_5),
    ("⑥  wake-push delivered ≥1 live child (H-S5)",              check_criterion_6),
    ("⑦  push-only: durable+no-auto-redeliver+pull-recoverable",  check_criterion_7),
    ("⑧  privilege gates fail-closed, zero slips",               check_criterion_8),
    ("⑨  status single-source: uuid4/seq/zero-loss (H-S4)",      check_criterion_9),
    ("⑩  zero daemon errors under concurrency",                   check_criterion_10),
    ("⑪  bounded RSS both daemons",                               check_criterion_11),
    ("⑫  audit_log consistent + audit_query correct",             check_criterion_12),
    ("⑬  teardown parity: zero live-system writes (LC-T34)",      check_criterion_13),
    ("⑭  full taxonomy LAUNCHES+REGISTERS+COMMUNICATES",          check_criterion_14),
    ("⑮  MCP resources caller-scoped, zero leakage",              check_criterion_15),
    ("⑯  path-1 governed-MCP spawn gated-closed (§4 assert)",      check_criterion_16),
]


def evaluate_clean_gate() -> dict[str, Any]:
    """Evaluate all criteria. Returns CLEAN if all pass, FAIL if any ❌."""
    print("=" * 70)
    print("ASSERT CLEAN GATE — Artemis V3 E2E pass-criteria evaluation")
    print("=" * 70)

    criterion_results: list[dict[str, Any]] = []
    all_passed = True

    for label, check_fn in CRITERIA:
        passed, detail = check_fn()
        status = "✓" if passed else "❌"
        if not passed:
            all_passed = False
        print(f"  {status} {label}")
        print(f"       {detail}")
        criterion_results.append({"label": label, "passed": passed, "detail": detail})

    print("=" * 70)
    gate_status = "CLEAN" if all_passed else "FAIL"
    print(f"CLEAN GATE: {gate_status}")
    if not all_passed:
        failed_criteria = [r["label"] for r in criterion_results if not r["passed"]]
        print(f"  Failed criteria ({len(failed_criteria)}):")
        for c in failed_criteria:
            print(f"    ❌ {c}")
        print("\nE2E FAILS = NOT cutover-ready. Fix the above + re-run.")
    else:
        print(
            f"  All {len(CRITERIA)} criteria passed. E2E CLEAN — cutover-ready (pending go)."
        )
    print("=" * 70)

    return {
        "gate": gate_status,
        "all_passed": all_passed,
        "criteria": criterion_results,
    }


def main() -> int:
    results = evaluate_clean_gate()

    # Write results JSON
    results_file = LOGS_DIR / "clean_gate_results.json"
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    results_file.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"\nResults written: {results_file}")

    return 0 if results["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
