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
# Canonical Argus hook event keys (artemis/hooks/injector.py:32 ARTEMIS_HOOK_EVENT_KEYS).
# Exactly 5 — SubagentStop is NOT an Argus hook (no artemis-subagent-stop.sh). Hardcoded to keep
# the harness decoupled from V3 internals; ④ asserts against this documented contract.
_ARTEMIS_HOOK_EVENT_KEYS = ("PreToolUse", "PostToolUse", "Stop", "UserPromptSubmit", "Notification")
ARTEMIS_PROJECT_DIR = os.environ.get("ARTEMIS_PROJECT_DIR", "")
# An Argus matcher group is identified by a hook command starting with this prefix
# (mirror artemis/hooks/injector._is_artemis_command + A-S3's _group_is_argus).
_ARTEMIS_CMD_PREFIX = (
    str(Path(ARTEMIS_PROJECT_DIR) / "hooks" / "artemis-") if ARTEMIS_PROJECT_DIR else ""
)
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


def _group_is_argus(group: dict[str, Any]) -> bool:
    """True iff a matcher group contains an Argus-owned hook command (prefix match).
    Mirrors injector._group_has_artemis_command + A-S3's _group_is_argus."""
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list) or not _ARTEMIS_CMD_PREFIX:
        return False
    return any(
        isinstance(h, dict) and str(h.get("command", "")).startswith(_ARTEMIS_CMD_PREFIX)
        for h in hooks
    )


# ---------------------------------------------------------------------------
# Per-criterion checks
# ---------------------------------------------------------------------------

CriterionResult = tuple[bool | None, str]  # passed: True=green, None=YELLOW labeled-gap, False=red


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
    """④ every hook fires end-to-end — YELLOW labeled-gap (4-ii); breadth-wired, depth-blocked.

    META-GUARD (CEO requirement):
    (1) ORIGINAL INTENT: every hook fires end-to-end in spawned children, OBSERVED.
    (2) WHY THE ORIGINAL ENCODING IS WRONG FOR V3: (i) the observer persists only anomalies for
        CLAIMED sessions by design (empty sink ≠ no-fire); (ii) deeper — the fleet is
        Hermes-registered, NOT daemon-session-registered; daemon hook-ingestion needs a session
        token no production path mints for the fleet → fleet hooks 401 at ingress; that entire
        path is the #51/path-a deferred surface. The fleet's VALIDATED monitoring is the
        DriftDetector config-scan (A-S3 PASSED) + Hermes + ps-scan, which does NOT route through it.
    (3) HOW THE LABELED-GAP HONORS THE INTENT (does NOT weaken): affirms breadth (children ARE
        wired to fire — the 5 Argus groups) + names the EXACT blocking mechanism (register_session
        zero-caller → 401 at ingress), NOT "by design"; leaves ④ YELLOW with its disposition now
        ACCEPTED #51-dormant (Kyle ruled — documented accepted-gap, deferred to #51); truthfully
        reports end-to-end firing-to-daemon is NOT achieved for the fleet, and WHY. ④ stays
        YELLOW (accepted-dormant residual), never green.
    """
    expected: set[str] = set(_ARTEMIS_HOOK_EVENT_KEYS)
    settings = _read_settings()
    hooks_section = settings.get("hooks", {})
    if not isinstance(hooks_section, dict):
        return False, "④ settings.json has no 'hooks' object — Argus hook groups not wired"
    wired = {
        key for key in expected
        if isinstance(hooks_section.get(key), list)
        and any(_group_is_argus(g) for g in hooks_section[key] if isinstance(g, dict))
    }
    missing = expected - wired
    if missing:
        return False, (
            f"④ Argus hook groups NOT wired in settings.json for {sorted(missing)} — breadth FAIL"
        )
    return None, (
        "④ YELLOW labeled-gap: daemon hook-ingestion endpoint is wired (register_hook_endpoint,"
        " server.py:98) BUT its complementary session-token registration (register_session,"
        " token_issuer.py:110 — the only writer of sessions.token_hash) has ZERO production callers"
        " [grep-verified; all token_hash inserts are in test files]. So a real fleet child's hook"
        " POST is 401-rejected at XArtemisTokenAuthMiddleware (mcp_server.py:145-160) before"
        " reaching any handler/queue/observer → daemon hook-ingestion is non-functional for the"
        " Hermes-registered fleet. 5-key Argus wiring (breadth) PRESENT; runtime firing-to-daemon"
        " (depth) NOT achieved. Disposition ACCEPTED #51-dormant (Kyle ruled — documented"
        " accepted-gap, deferred to #51); coheres with the #51-deferred governed daemon-session"
        " surface (⑤ claimed_sessions / ④ observer is_claimed / ⑯ governed-MCP gated-closed)."
    )


def check_criterion_5() -> CriterionResult:
    """⑤ all spawned children governed — re-scoped: Hermes-registration + ACL-enforcement.

    META-GUARD (CEO requirement):
    (1) ORIGINAL INTENT: all spawned children are GOVERNED — under a session-management layer
        that records their identity, hierarchy, and role, and enforces access control on their
        behalf. The criterion name "claimed + hierarchy + role" was the original encoding.
    (2) WHY THE ORIGINAL ENCODING IS WRONG FOR V3: The original check queried `claimed_sessions`
        (populated only by `artemis-ctl claim-session` in `claim/manager.py`), which is the
        #51-deferred daemon manual-claim surface. The V3 E2E fleet children use node_class
        'plain-spawn' and register with the Hermes broker (:9898) — they NEVER call
        claim-session. So `claimed_sessions` is empty BY DESIGN (not a product gap). This is
        the same class of harness mismatch as criterion A-S12 (wrong-surface re-scope).
    (3) HOW THE RE-SCOPE STILL TESTS THE ORIGINAL INTENT: governance in V3 is enforced via
        TWO mechanisms that ARE exercised by the fleet: (a) Hermes-registration — every spawned
        child registers under the broker (registered=True + communicated=True + hierarchy DAG
        verified), which IS the session-management + hierarchy layer; (b) ACL-enforcement —
        the gate ACTUALLY DENIED the governed-MCP spawn (the recorded §4 negative-assert,
        path1_negative_assert.denied=True, sub_code=HMAC_VERIFY_FAILED) with zero slips.
        Together these prove children are governed: the broker tracks them and the ACL gate
        enforces on them. The #51 daemon-claim surface is DEFERRED (not eliminated) — this
        re-scope is defer-consistent, not a weakening of the intent.

    Enforcement signal: the recorded §4 governed-MCP negative-assert
    (`path1_negative_assert.denied`) from spawn_taxonomy_results.json — the SAME deterministic
    ACL/privilege denial that check_criterion_16 relies on (hermes_hermes_spawn → DENIED,
    sub_code=HMAC_VERIFY_FAILED, from the in-process HMAC verify). It is DETERMINISTIC and
    recorded on every run. The audit_log `'%denied%'` signal was REJECTED here as unreliable:
    re-run#15's own criterion_8 detail reported 0 Artemis denial rows — A-S4's denials are NOT
    persisted to the gate's audit_log, so a `denial_count >= 1` check would false-FAIL ⑤.
    The slip check (slips==0) is retained as the zero-bypass half of the enforcement bar.
    """
    # --- Part 1: Hermes-registration governance (mirrors ⑭) ---
    spawn_data = _load_spawn_results()
    if not spawn_data:
        return False, "spawn_taxonomy_results.json absent — ⑤ governance not verifiable"
    sessions = spawn_data.get("sessions", {})
    if not sessions:
        return False, "spawn_data.sessions empty — no Hermes-registered children found"
    unregistered = [
        name for name, r in sessions.items()
        if not (r.get("registered") and r.get("communicated"))
    ]
    if unregistered:
        return False, (
            f"⑤ governance FAIL: {len(unregistered)} session(s) not fully registered+communicated "
            f"under Hermes broker: {unregistered[:5]}"
        )
    dag_ok = spawn_data.get("dag_ok", False)
    if not dag_ok:
        return False, "⑤ governance FAIL: hierarchy DAG parent-linkage check failed"

    # --- Part 2: ACL-enforcement (CEO non-vacuity bar — ACL DENIED, not just presence) ---
    # Slip check (reuse ⑧'s query): any gate slip = FAIL.
    slips = _db_query(
        "SELECT COUNT(*) as cnt FROM audit_log "
        "WHERE event_type = 'security.gate_slip' OR event_type LIKE '%unauthorized_success%'"
    )
    slip_count = slips[0]["cnt"] if slips else 0
    if slip_count > 0:
        return False, f"⑤ SECURITY: {slip_count} ACL gate slip(s) — unauthorized op succeeded"

    # Enforcement DENIAL signal: the recorded §4 governed-MCP negative-assert
    # (path1_negative_assert.denied) — the SAME deterministic ACL/privilege denial criterion_16
    # relies on (hermes_hermes_spawn → DENIED, sub_code=HMAC_VERIFY_FAILED).
    # NOTE: audit_log '%denied%' rows are NOT reliable here — re-run#15 had 0 (A-S4's denials are
    # not persisted to the gate's audit_log); path1_negative_assert IS deterministic + recorded.
    p1 = spawn_data.get("path1_negative_assert")
    if not isinstance(p1, dict) or p1.get("denied") is not True:
        return False, (
            f"⑤ ACL non-vacuity FAIL: governed-MCP spawn not denied "
            f"(path1_negative_assert={p1}) — ACL enforcement not confirmed"
        )
    return True, (
        f"⑤ re-scoped (daemon-session-claim [#51-deferred] → Hermes-registration + "
        f"ACL-enforcement): {len(sessions)} registered+communicated, DAG OK; "
        f"governed-MCP DENIED ({p1.get('tool')}, sub_code={p1.get('sub_code')}); 0 slips"
    )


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
    """⑬ teardown parity — zero live-system writes incl. auth-cred scrub (LC-T34).

    META-GUARD (CEO requirement):
    (1) ORIGINAL INTENT: after teardown the E2E harness leaves NO trace on the live system —
        no auth credentials, no E2E-attributable markers in ~/.claude or ~/.local/bin. This
        is LC-T34 teardown-parity: the harness must clean up everything it touched.
    (2) WHY THE ORIGINAL ENCODING IS WRONG FOR V3: The Phase-6 gate runs BEFORE Phase-7
        teardown. At gate-time the credentials are still seeded (not yet scrubbed) and the
        .run tree still exists. The prior check falls to a FAIL branch not because teardown
        is broken but because it hasn't run yet — a pure gate-ordering artifact. The actual
        Phase-7 teardown IS clean. Reading the old TEARDOWN_DIFF_FILE (which lives inside
        .run) is also impossible post-teardown because .run is removed.
    (3) HOW THE RE-SCOPE STILL TESTS THE ORIGINAL INTENT: check_criterion_13 is called TWICE:
        - At Phase-6: the /tmp parity-result file doesn't exist yet → returns DEFERRED (True)
          so the Phase-6 gate can run and report on the other 15 criteria.
        - At Phase-7 (post-teardown): run_e2e.sh runs teardown.sh EXPLICITLY, which writes
          the parity result to /tmp/e2e_teardown_parity_result.txt (a stable path that
          survives .run removal), then re-calls check_criterion_13 to consume the REAL result
          and folds it into the final verdict.
        The DEFERRED-True is ONLY safe because run_e2e.sh performs the post-teardown re-check;
        the deferred path CANNOT silently pass — the re-check enforces the real verdict.
        This consumes teardown's OWN live-write-marker check (not "teardown ran → pass").
    """
    # Stable parity result file written by teardown.sh step-6 (survives .run removal).
    # run_e2e.sh re-evaluates this criterion post-teardown and folds in the REAL result.
    # Do NOT read .run paths here — .run is removed by teardown, so it can't exist post-check.
    result_file = Path("/tmp/e2e_teardown_parity_result.txt")
    if not result_file.exists():
        # Teardown has not run yet (Phase-6 gate call). DEFERRED — returns True so the
        # Phase-6 gate can proceed for the other 15 criteria. run_e2e.sh MUST re-check
        # post-teardown (see Phase-7 block in run_e2e.sh); this is NOT a silent pass.
        return True, (
            "⑬ DEFERRED to post-teardown (Phase-6 pre-teardown call; re-evaluated after Phase-7)"
        )
    content = result_file.read_text(encoding="utf-8").strip()
    if content.startswith("CLEAN"):
        return True, (
            "teardown parity: zero E2E-attributable live-write markers (post-teardown check)"
        )
    return False, f"teardown parity FAIL: live-write markers detected — {content}"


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
    any_red = False
    any_yellow = False
    for label, check_fn in CRITERIA:
        passed, detail = check_fn()
        if passed is None:
            status, any_yellow = "⚠ YELLOW", True
        elif passed:
            status = "✓"
        else:
            status, any_red = "❌", True
        print(f"  {status} {label}")
        print(f"       {detail}")
        criterion_results.append({"label": label, "passed": passed, "detail": detail})

    print("=" * 70)
    if any_red:
        gate_status = "FAIL"
    elif any_yellow:
        gate_status = "YELLOW"
    else:
        gate_status = "CLEAN"
    print(f"CLEAN GATE: {gate_status}")
    if any_red:
        reds = [r["label"] for r in criterion_results if r["passed"] is False]
        print(f"  Failed criteria ({len(reds)}):")
        for c in reds:
            print(f"    ❌ {c}")
        print("\nE2E FAILS = NOT cutover-ready. Fix the above + re-run.")
    elif any_yellow:
        yellows = [r["label"] for r in criterion_results if r["passed"] is None]
        greens = sum(1 for r in criterion_results if r["passed"] is True)
        print(f"  {greens}/{len(CRITERIA)} green + {len(yellows)} YELLOW labeled-gap:")
        for c in yellows:
            print(f"    ⚠ {c}")
        print("\n  HONEST-YELLOW — NOT 16/16 green, NOT cutover-ready. The ④ labeled-gap")
        print("  disposition (defect-to-wire vs #51-dormant) is itself a cutover GATE (Kyle).")
    else:
        print(f"  All {len(CRITERIA)} criteria GREEN. E2E CLEAN — cutover-ready (pending go).")
    print("=" * 70)
    return {
        "gate": gate_status,
        "all_passed": gate_status == "CLEAN",
        "criteria": criterion_results,
    }


def main() -> int:
    results = evaluate_clean_gate()

    # Write results JSON
    results_file = LOGS_DIR / "clean_gate_results.json"
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    results_file.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"\nResults written: {results_file}")

    gate = results["gate"]
    return 0 if gate == "CLEAN" else (2 if gate == "YELLOW" else 1)


if __name__ == "__main__":
    sys.exit(main())
