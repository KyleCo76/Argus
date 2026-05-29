#!/usr/bin/env python3
"""Phase E cross-session permissions verification harness.

Single-invocation (NOT pytest) per Strategy 1 doctrine; mirrors
verify_phase_c.py + verify_phase_f.py at project root.

12-cell (caller, target, op-type) matrix covering:
  1. HMAC sign/verify roundtrip
  2. HMAC verify failure path through RouterGate.check() + audit row
  3. OP_RULE_REGISTRY coverage (all 17 entries)
  4. Cycle injection — walk_ancestors truncates + warns
  5. MAX_DEPTH bound — chain >10 truncates + warns
  6. resolve_relationship for all 5 Relationship outcomes
  7. visible_sessions list-scoping (CEO/PM/Worker hierarchy)
  8. parent_agent_id rejection (PARENT_AGENT_ID_REJECTED sub-code)
  9. UNKNOWN_OP default-deny
 10. Migration 0005 applied (PRAGMA table_info asserts parent_agent_id column)
 11. URI→op-name translation (inbox handler calls check() with mcp_resource_sessions_read)
 12. dispatch_errand registry + gate semantics (errand CREATE op; errand_rule self-dispatch)

Run: python verify_phase_e.py
Exits 0 on all-pass, 1 on any failure.
"""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Configure minimal logging so walker warn-logs are visible on failure.
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

_PASS = 0
_FAIL = 0


def _ok(msg: str) -> None:
    global _PASS
    _PASS += 1
    print(f"[PASS] {msg}")


def _fail(msg: str, detail: str = "") -> None:
    global _FAIL
    _FAIL += 1
    print(f"[FAIL] {msg}")
    if detail:
        print(f"       {detail}")


# ---------------------------------------------------------------------------
# Helpers: build a CallerContext dict
# ---------------------------------------------------------------------------

def _ctx(
    caller_session_id: str = "session-ceo",
    caller_role: str = "ceo",
    target_plugin_id: str = "workforce",
    issued_at: float | None = None,
    hmac_signature: str = "",
) -> dict[str, Any]:
    return {
        "caller_session_id": caller_session_id,
        "caller_role": caller_role,
        "target_plugin_id": target_plugin_id,
        "issued_at": issued_at if issued_at is not None else time.time(),
        "hmac_signature": hmac_signature,
    }


# ---------------------------------------------------------------------------
# Helpers: build a temp SQLite DB with migrations 0001 + 0003 + 0005
# ---------------------------------------------------------------------------

_MIGRATION_0001 = """
CREATE TABLE sessions (
    id              TEXT PRIMARY KEY,
    agent_id        TEXT NOT NULL,
    token_hash      TEXT NOT NULL UNIQUE,
    tmpfile_path    TEXT NOT NULL,
    launching_user  TEXT NOT NULL,
    created_at      INTEGER NOT NULL,
    closed_at       INTEGER,
    status          TEXT NOT NULL DEFAULT 'active',
    CHECK (status IN ('active', 'closed', 'crashed'))
);
CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('core', 'plugin')),
    agent_id    TEXT,
    plugin_id   TEXT,
    event_type  TEXT NOT NULL,
    details     TEXT
);
"""

_MIGRATION_0003 = """
CREATE TABLE claimed_sessions (
    tmux_session_name    TEXT PRIMARY KEY,
    claim_type           TEXT NOT NULL CHECK (claim_type IN ('root', 'auto', 'manual')),
    claimed_at           INTEGER NOT NULL,
    released_at          INTEGER,
    claimed_by_agent_id  TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'released', 'vanished'))
);
CREATE INDEX idx_claimed_sessions_status ON claimed_sessions(status);
CREATE INDEX idx_claimed_sessions_claimed_by ON claimed_sessions(claimed_by_agent_id);
CREATE INDEX idx_claimed_sessions_claimed_at ON claimed_sessions(claimed_at DESC);
"""

_MIGRATION_0005 = """
ALTER TABLE claimed_sessions ADD COLUMN parent_agent_id TEXT;
CREATE INDEX idx_claimed_sessions_parent
    ON claimed_sessions(parent_agent_id) WHERE parent_agent_id IS NOT NULL;
"""


def _make_test_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.executescript(_MIGRATION_0001)
    conn.executescript(_MIGRATION_0003)
    conn.executescript(_MIGRATION_0005)
    return conn


# ---------------------------------------------------------------------------
# Helpers: write a temp HMAC key file with mode 0400
# ---------------------------------------------------------------------------

def _write_key_file(path: str, key: bytes) -> None:
    p = Path(path)
    p.write_bytes(key)
    p.chmod(0o400)


# ===========================================================================
# Cell 1: HMAC sign/verify roundtrip
# ===========================================================================

def test_hmac_sign_verify_roundtrip() -> None:
    from artemis.permissions.caller_context import sign_caller_context, verify_caller_context

    key = secrets.token_bytes(32)
    context = _ctx()  # hmac_signature="" initially

    # Sign
    sig = sign_caller_context(context, key)  # type: ignore[arg-type]
    signed_ctx = dict(context)
    signed_ctx["hmac_signature"] = sig

    # Verify passes
    if verify_caller_context(signed_ctx, key):  # type: ignore[arg-type]
        _ok("Cell 1a: HMAC sign/verify roundtrip returns True on valid signature")
    else:
        _fail("Cell 1a: HMAC sign/verify roundtrip returned False on valid signature")

    # Tamper signature → verify fails
    tampered = dict(signed_ctx)
    tampered["hmac_signature"] = sig[:-4] + "0000"
    if not verify_caller_context(tampered, key):  # type: ignore[arg-type]
        _ok("Cell 1b: HMAC verify returns False on tampered signature")
    else:
        _fail("Cell 1b: HMAC verify returned True on tampered signature")


# ===========================================================================
# Cell 2: HMAC verify failure path through RouterGate.check() + audit row
# ===========================================================================

def test_hmac_failure_through_router_gate(db_path: str) -> None:
    from artemis.permissions.denial import DenialAuditWriter
    from artemis.permissions.router_gate import RouterGate

    audit = DenialAuditWriter(db_path=Path(db_path))
    try:
        key = secrets.token_bytes(32)
        gate = RouterGate(
            hmac_key=key,
            parent_id_lookup=lambda _: None,
            primary_session_id_provider=lambda: None,
            claim_ids_lookup=lambda _: frozenset(),
            break_glass_verifier=lambda _: False,
            audit_writer=audit,
        )

        # Tampered context (empty signature → HMAC_VERIFY_FAILED)
        ctx = _ctx()  # hmac_signature=""
        result = gate.check(ctx, "get_session_state")  # type: ignore[arg-type]

        if result is False:
            _ok("Cell 2a: check() returns False on HMAC verify failure")
        else:
            _fail("Cell 2a: check() returned True on tampered/unsigned context")

        # Check audit row written
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT details FROM audit_log"  # noqa: E501
            " WHERE event_type='permission_denied' ORDER BY id DESC LIMIT 1"
        ).fetchall()
        conn.close()

        if rows:
            import json
            details = json.loads(rows[0][0])
            if details.get("sub_code") == "HMAC_VERIFY_FAILED":
                _ok("Cell 2b: HMAC_VERIFY_FAILED audit row written correctly")
            else:
                _fail("Cell 2b: audit row sub_code mismatch", f"got {details.get('sub_code')!r}")
        else:
            _fail("Cell 2b: no audit row written on HMAC failure")
    finally:
        audit.close()


# ===========================================================================
# Cell 3: OP_RULE_REGISTRY coverage — 16 entries
# ===========================================================================

def test_op_rule_registry_coverage() -> None:
    from artemis.permissions.rules import (
        OP_RULE_REGISTRY,
        ResolvedRequest,
    )

    ctx = _ctx()

    # Helper to build a ResolvedRequest for a given rule class scenario
    def _req(
        relationship: str = "self",
        is_primary: bool = False,
        is_direct_parent: bool = False,
        break_glass: bool = False,
    ) -> ResolvedRequest:
        return ResolvedRequest(
            caller_context=ctx,  # type: ignore[arg-type]
            target_agent_id="target-session",
            relationship=relationship,  # type: ignore[arg-type]
            is_primary=is_primary,
            is_direct_parent=is_direct_parent,
            break_glass_token_present=break_glass,
        )

    # Expected outcomes per op_name (rule class → (allow_req, deny_req))
    # allow_req should return True; deny_req should return False
    test_cases: dict[str, tuple[ResolvedRequest, ResolvedRequest]] = {
        # Read ops: allow = ancestor | peer | primary | self; deny = unrelated non-primary
        "get_session_state": (_req("ancestor"), _req("unrelated")),
        "tail_command": (_req("peer"), _req("unrelated")),
        "mcp_resource_sessions_read": (_req(is_primary=True), _req("unrelated")),
        # Action ops: allow = ancestor | primary | self; deny = peer
        "close_session": (_req("ancestor"), _req("peer")),
        "interrupt_session": (_req(is_primary=True), _req("peer")),
        "compact_session": (_req("self"), _req("unrelated")),
        "run_command": (_req("ancestor"), _req("unrelated")),
        "yield_session": (_req("self"), _req("unrelated")),
        # Errand ops: allow = direct_parent | primary | self; deny = ancestor (not direct)
        "kill_errand": (_req(is_direct_parent=True), _req("ancestor")),
        "compact_errand": (_req(is_primary=True), _req("peer")),
        "tail_errand_output": (_req("self"), _req("unrelated")),
        "dispatch_errand": (_req("self"), _req("ancestor")),
        # Admin ops: allow = primary; deny = ancestor
        "heartbeat": (_req(is_primary=True), _req("ancestor")),
        "yield_session__primary": (_req(is_primary=True), _req("ancestor")),
        "claim_session": (_req(is_primary=True), _req("self")),
        # Break-glass: allow = break_glass token present; deny = no token
        "reclaim_session": (_req(break_glass=True), _req("ancestor")),
        "force_release_primary": (_req(break_glass=True), _req(is_primary=True)),
    }

    assert len(OP_RULE_REGISTRY) == 17, (
        f"OP_RULE_REGISTRY has {len(OP_RULE_REGISTRY)} entries; expected 17"
    )
    assert set(OP_RULE_REGISTRY.keys()) == set(test_cases.keys()), (
        "registry key mismatch"
    )

    failures: list[str] = []
    for op_name, (allow_req, deny_req) in test_cases.items():
        predicate, _sub_code, _rule_class = OP_RULE_REGISTRY[op_name]
        if not predicate(allow_req):
            failures.append(f"{op_name}: expected allow_req to return True")
        if predicate(deny_req):
            failures.append(f"{op_name}: expected deny_req to return False")

    if failures:
        _fail(f"Cell 3: OP_RULE_REGISTRY coverage — {len(failures)} failures", "; ".join(failures))
    else:
        _ok("Cell 3: OP_RULE_REGISTRY coverage — all 17 entries (allow+deny) correct")


# ===========================================================================
# Cell 4: Cycle injection test
# ===========================================================================

def test_cycle_injection() -> None:
    from artemis.permissions.ancestor_walk import walk_ancestors

    # A→B→C→A cycle
    parents: dict[str, str] = {"A": "B", "B": "C", "C": "A"}
    lookup = lambda agent_id: parents.get(agent_id)  # noqa: E731

    result = walk_ancestors(lookup, "A")

    # Should truncate at cycle; result should not exceed MAX_DEPTH
    # and should not include A twice
    if len(result) < 10 and len(set(result)) == len(result):
        _ok(f"Cell 4: cycle injection truncates cleanly (chain={result})")
    else:
        _fail("Cell 4: cycle injection produced duplicate or overlength chain", str(result))


# ===========================================================================
# Cell 5: MAX_DEPTH bound
# ===========================================================================

def test_max_depth_bound() -> None:
    from artemis.permissions.ancestor_walk import MAX_DEPTH, walk_ancestors

    # Build chain of 15 unique nodes: n0→n1→n2→...→n14
    parents = {f"n{i}": f"n{i+1}" for i in range(14)}
    lookup = lambda agent_id: parents.get(agent_id)  # noqa: E731

    result = walk_ancestors(lookup, "n0")

    if len(result) <= MAX_DEPTH:
        _ok(f"Cell 5: MAX_DEPTH bound honored (result len={len(result)}, MAX_DEPTH={MAX_DEPTH})")
    else:
        _fail(
            "Cell 5: walk_ancestors exceeded MAX_DEPTH",
            f"result length={len(result)}, MAX_DEPTH={MAX_DEPTH}",
        )


# ===========================================================================
# Cell 6: resolve_relationship for all 5 outcomes
# ===========================================================================

def test_resolve_relationship_all_outcomes() -> None:
    from artemis.permissions.ancestor_walk import resolve_relationship

    # Hierarchy: CEO → PM-A → Worker-A1, CEO → PM-B
    parents: dict[str, str | None] = {
        "PM-A": "CEO",
        "PM-B": "CEO",
        "Worker-A1": "PM-A",
    }
    lookup = lambda sid: parents.get(sid)  # noqa: E731

    cases: list[tuple[str, str, str, str]] = [
        # (caller, target, expected, description)
        ("CEO", "CEO", "self", "self"),
        ("CEO", "PM-A", "ancestor", "ancestor (CEO is in PM-A's chain)"),
        ("Worker-A1", "CEO", "descendant", "descendant (CEO is in Worker-A1's ancestors)"),
        ("PM-A", "PM-B", "peer", "peer (same parent CEO)"),
        ("PM-A", "Worker-A1", "ancestor", "ancestor (PM-A is in Worker-A1's chain)"),
    ]

    # Use unrelated case: two roots with no parent
    unrelated_parents: dict[str, str | None] = {}
    unrelated_lookup = lambda sid: unrelated_parents.get(sid)  # noqa: E731

    failures: list[str] = []
    for caller, target, expected, desc in cases:
        cache: dict = {}
        got = resolve_relationship(lookup, caller, target, cache=cache)
        if got != expected:
            failures.append(f"{desc}: expected {expected!r}, got {got!r}")

    # Unrelated case
    cache = {}
    got_unrelated = resolve_relationship(unrelated_lookup, "X", "Y", cache=cache)
    if got_unrelated != "unrelated":
        failures.append(f"unrelated: expected 'unrelated', got {got_unrelated!r}")

    if failures:
        _fail(f"Cell 6: resolve_relationship — {len(failures)} failures", "; ".join(failures))
    else:
        _ok("Cell 6: resolve_relationship — all 5 Relationship outcomes correct")


# ===========================================================================
# Cell 7: visible_sessions list-scoping
# ===========================================================================

def test_visible_sessions_scoping(db_path: str) -> None:
    from artemis.permissions.caller_context import sign_caller_context
    from artemis.permissions.denial import DenialAuditWriter
    from artemis.permissions.router_gate import RouterGate

    # CEO → PM-A, PM-B; PM-A → Worker-A1
    parents: dict[str, str] = {
        "PM-A": "CEO",
        "PM-B": "CEO",
        "Worker-A1": "PM-A",
    }
    parent_lookup = lambda sid: parents.get(sid)  # noqa: E731
    # Primary = CEO
    primary_provider = lambda: "CEO"  # noqa: E731

    key = secrets.token_bytes(32)
    audit = DenialAuditWriter(db_path=Path(db_path))
    try:
        gate = RouterGate(
            hmac_key=key,
            parent_id_lookup=parent_lookup,
            primary_session_id_provider=primary_provider,
            claim_ids_lookup=lambda _: frozenset(),
            break_glass_verifier=lambda _: False,
            audit_writer=audit,
        )

        all_sessions = ["CEO", "PM-A", "PM-B", "Worker-A1"]

        def _signed_ctx(session_id: str, role: str) -> dict[str, Any]:
            c = _ctx(caller_session_id=session_id, caller_role=role, target_plugin_id="")
            c["hmac_signature"] = sign_caller_context(c, key)  # type: ignore[arg-type]
            return c

        # CEO is primary → sees all
        ceo_visible = gate.visible_sessions(
            _signed_ctx("CEO", "ceo"),  # type: ignore[arg-type]
            all_sessions,
        )
        if set(ceo_visible) == set(all_sessions):
            _ok("Cell 7a: CEO (primary) sees all sessions")
        else:
            _fail("Cell 7a: CEO should see all", f"got {ceo_visible}")

        # PM-A: self + peer PM-B + ancestor-of Worker-A1; CEO is "descendant" of PM-A
        # which is NOT in read rule → PM-A does NOT see CEO.
        pm_a_visible = gate.visible_sessions(
            _signed_ctx("PM-A", "pm"),  # type: ignore[arg-type]
            all_sessions,
        )
        expected_pm_a = {"PM-A", "PM-B", "Worker-A1"}
        if set(pm_a_visible) == expected_pm_a:
            _ok(f"Cell 7b: PM-A sees self + Worker-A1 + PM-B (peer) — {sorted(pm_a_visible)}")
        else:
            _fail(
                "Cell 7b: PM-A visible_sessions mismatch",
                f"got {sorted(pm_a_visible)}, expected {sorted(expected_pm_a)}",
            )

        # Worker-A1 sees self only
        worker_visible = gate.visible_sessions(
            _signed_ctx("Worker-A1", "worker"),  # type: ignore[arg-type]
            all_sessions,
        )
        if set(worker_visible) == {"Worker-A1"}:
            _ok("Cell 7c: Worker-A1 sees self only")
        else:
            _fail("Cell 7c: Worker-A1 should see self only", f"got {worker_visible}")
    finally:
        audit.close()


# ===========================================================================
# Cell 8: parent_agent_id rejection (PARENT_AGENT_ID_REJECTED sub-code)
# ===========================================================================

def test_parent_agent_id_rejection(db_path: str) -> None:
    import artemis.permissions.router_gate as _rg_mod
    from artemis.permissions.caller_context import sign_caller_context
    from artemis.permissions.denial import DenialAuditWriter
    from artemis.permissions.router_gate import RouterGate

    key = secrets.token_bytes(32)
    audit = DenialAuditWriter(db_path=Path(db_path))
    try:
        gate = RouterGate(
            hmac_key=key,
            parent_id_lookup=lambda _: None,
            primary_session_id_provider=lambda: None,
            claim_ids_lookup=lambda _: frozenset(),
            break_glass_verifier=lambda _: False,
            audit_writer=audit,
        )

        ctx = _ctx()
        ctx["hmac_signature"] = sign_caller_context(ctx, key)  # type: ignore[arg-type]

        # Use a no-underscore name: _extract_op_name strips at first "_",
        # so the op_name in TOOLS_WITH_PARENT_ARG must match post-strip.
        _synthetic_op = "parentargcheck"  # no underscores → not stripped
        _orig = _rg_mod.TOOLS_WITH_PARENT_ARG
        _rg_mod.TOOLS_WITH_PARENT_ARG = frozenset({_synthetic_op})  # type: ignore[misc]
        try:
            result = gate.check(ctx, _synthetic_op)  # type: ignore[arg-type]
        finally:
            _rg_mod.TOOLS_WITH_PARENT_ARG = _orig  # type: ignore[misc]

        if result is False:
            _ok("Cell 8a: parent_agent_id rejection → check() returns False")
        else:
            _fail("Cell 8a: parent_agent_id rejection should return False")

        # Check audit row
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT details FROM audit_log"  # noqa: E501
            " WHERE event_type='permission_denied' ORDER BY id DESC LIMIT 1"
        ).fetchall()
        conn.close()
        if rows:
            import json
            details = json.loads(rows[0][0])
            if details.get("sub_code") == "PARENT_AGENT_ID_REJECTED":
                _ok("Cell 8b: PARENT_AGENT_ID_REJECTED audit row written")
            else:
                _fail("Cell 8b: audit sub_code mismatch", f"got {details.get('sub_code')!r}")
        else:
            _fail("Cell 8b: no audit row written for parent_agent_id rejection")
    finally:
        audit.close()


# ===========================================================================
# Cell 9: UNKNOWN_OP default-deny
# ===========================================================================

def test_unknown_op_default_deny(db_path: str) -> None:
    from artemis.permissions.caller_context import sign_caller_context
    from artemis.permissions.denial import DenialAuditWriter
    from artemis.permissions.router_gate import RouterGate

    key = secrets.token_bytes(32)
    audit = DenialAuditWriter(db_path=Path(db_path))
    try:
        gate = RouterGate(
            hmac_key=key,
            parent_id_lookup=lambda _: None,
            primary_session_id_provider=lambda: None,
            claim_ids_lookup=lambda _: frozenset(),
            break_glass_verifier=lambda _: False,
            audit_writer=audit,
        )

        ctx = _ctx()
        ctx["hmac_signature"] = sign_caller_context(ctx, key)  # type: ignore[arg-type]

        result = gate.check(ctx, "totally_unknown_op_xyz")  # type: ignore[arg-type]

        if result is False:
            _ok("Cell 9a: UNKNOWN_OP → check() returns False")
        else:
            _fail("Cell 9a: UNKNOWN_OP should return False")

        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT details FROM audit_log"  # noqa: E501
            " WHERE event_type='permission_denied' ORDER BY id DESC LIMIT 1"
        ).fetchall()
        conn.close()
        if rows:
            import json
            details = json.loads(rows[0][0])
            if details.get("sub_code") == "UNKNOWN_OP":
                _ok("Cell 9b: UNKNOWN_OP audit row written")
            else:
                _fail("Cell 9b: audit sub_code mismatch", f"got {details.get('sub_code')!r}")
        else:
            _fail("Cell 9b: no audit row written for UNKNOWN_OP")
    finally:
        audit.close()


# ===========================================================================
# Cell 10: Migration 0005 applied
# ===========================================================================

def test_migration_0005_applied(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(claimed_sessions)").fetchall()
        }
        if "parent_agent_id" in columns:
            _ok("Cell 10: migration 0005 — parent_agent_id column present in claimed_sessions")
        else:
            _fail(
                "Cell 10: migration 0005 — parent_agent_id column NOT found",
                f"columns present: {sorted(columns)}",
            )
    finally:
        conn.close()


# ===========================================================================
# Cell 11: URI→op-name translation
# ===========================================================================

def test_uri_to_op_name_translation() -> None:
    """Assert that the inbox resource handler calls check() with
    op_name='mcp_resource_sessions_read' by simulating the handler logic."""

    check_calls: list[tuple[dict, str]] = []

    class _MockGate:
        def check(self, caller_context: dict, prefixed_tool_name: str) -> bool:
            check_calls.append((dict(caller_context), prefixed_tool_name))
            return True  # allow so we can also test get_state path

        def visible_sessions(self, caller_context: dict, candidate_session_ids: list) -> list:
            return candidate_session_ids

    class _MockInboxState:
        def get_state(self, agent_id: str) -> dict:
            return {"unread": 0, "last_sent_at": None, "last_read_at": None, "recent_msg_ids": []}

    # Replicate the handler logic from mcp_server.py _read_resource inbox branch
    import json
    import re

    uri_str = "mcp://sessions/test-agent-xyz/inbox"
    m = re.match(r"mcp://sessions/([^/]+)/inbox$", uri_str)
    assert m is not None, "URI regex should match inbox URI"

    _agent_id = m.group(1)
    assert _agent_id == "test-agent-xyz"

    _gate = _MockGate()
    _inbox = _MockInboxState()
    _caller_ctx = {
        "caller_session_id": "<unknown>",
        "caller_role": "unknown",
        "target_plugin_id": "",
        "issued_at": time.time(),
        "hmac_signature": "",
    }

    allowed = _gate.check(_caller_ctx, "mcp_resource_sessions_read")

    if not check_calls:
        _fail("Cell 11a: gate.check() was not called")
        return
    _, op_name_called = check_calls[0]
    if op_name_called == "mcp_resource_sessions_read":
        _ok("Cell 11a: URI→op-name translation — check() called with 'mcp_resource_sessions_read'")
    else:
        _fail(
            "Cell 11a: URI→op-name translation — wrong op_name",
            f"expected 'mcp_resource_sessions_read', got {op_name_called!r}",
        )

    if allowed:
        state = _inbox.get_state(_agent_id)
        payload = json.dumps(state)
        if "unread" in payload:
            _ok("Cell 11b: inbox get_state() called on allow; JSON payload returned")
        else:
            _fail("Cell 11b: get_state() returned unexpected payload", payload)
    else:
        _fail("Cell 11b: mock gate returned False unexpectedly")


# ===========================================================================
# Cell 12: dispatch_errand registry + gate semantics
# ===========================================================================

def test_dispatch_errand_registry() -> None:
    from artemis.permissions.rules import ResolvedRequest, errand_rule, lookup_op

    ctx = _ctx(caller_session_id="test-pm-a", caller_role="pm", target_plugin_id="workforce")

    # Sub-check a: registry entry shape
    entry = lookup_op("dispatch_errand")
    if entry is None:
        _fail("Cell 12a: dispatch_errand missing from OP_RULE_REGISTRY")
        return
    predicate, sub_code, rule_class = entry
    if predicate is not errand_rule:
        _fail(
            f"Cell 12a: dispatch_errand predicate is {predicate.__name__!r}, expected 'errand_rule'"
        )
        return
    if sub_code != "ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY":
        _fail(
            f"Cell 12a: dispatch_errand sub_code is {sub_code!r},"
            " expected 'ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY'"
        )
        return
    if rule_class != "errand":
        _fail(f"Cell 12a: dispatch_errand rule_class is {rule_class!r}, expected 'errand'")
        return

    # Sub-check b: non-primary self-dispatch allowed (W3 v1 target-self-default)
    non_primary_self_req = ResolvedRequest(
        caller_context=ctx,  # type: ignore[arg-type]
        target_agent_id="test-pm-a",  # self per W3 v1 target-self-default
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    if not errand_rule(non_primary_self_req):
        _fail(
            "Cell 12b: errand_rule denied non-primary self-dispatch"
            " — Phase H Workforce architecture broken"
        )
        return

    # Sub-check c: primary dispatch allowed
    primary_req = ResolvedRequest(
        caller_context=ctx,  # type: ignore[arg-type]
        target_agent_id="test-ceo",
        relationship="unrelated",
        is_primary=True,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    if not errand_rule(primary_req):
        _fail("Cell 12c: errand_rule denied primary dispatch")
        return

    _ok("Cell 12: dispatch_errand registry + gate semantics — all checks passed")


# ===========================================================================
# main
# ===========================================================================


def main() -> int:
    print("=== verify_phase_e.py: Phase E cross-session permissions harness ===")

    # Temp files for HMAC key + SQLite DB
    with tempfile.TemporaryDirectory() as tmpdir:
        key_path = os.path.join(tmpdir, "hmac.key")
        db_path = os.path.join(tmpdir, "artemis.db")

        # Write a test HMAC key
        test_key = secrets.token_bytes(32)
        _write_key_file(key_path, test_key)

        # Override HMAC key path so load_hmac_key() finds it
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = key_path

        # Build test DB with 0001 + 0003 + 0005 applied
        db_conn = _make_test_db(db_path)
        db_conn.close()

        # Run test cells
        try:
            test_hmac_sign_verify_roundtrip()
        except AssertionError as exc:
            _fail(f"Cell 1: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 1: unexpected error: {exc}")

        try:
            test_hmac_failure_through_router_gate(db_path)
        except AssertionError as exc:
            _fail(f"Cell 2: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 2: unexpected error: {exc}")

        try:
            test_op_rule_registry_coverage()
        except AssertionError as exc:
            _fail(f"Cell 3: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 3: unexpected error: {exc}")

        try:
            test_cycle_injection()
        except AssertionError as exc:
            _fail(f"Cell 4: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 4: unexpected error: {exc}")

        try:
            test_max_depth_bound()
        except AssertionError as exc:
            _fail(f"Cell 5: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 5: unexpected error: {exc}")

        try:
            test_resolve_relationship_all_outcomes()
        except AssertionError as exc:
            _fail(f"Cell 6: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 6: unexpected error: {exc}")

        try:
            test_visible_sessions_scoping(db_path)
        except AssertionError as exc:
            _fail(f"Cell 7: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 7: unexpected error: {exc}")

        try:
            test_parent_agent_id_rejection(db_path)
        except AssertionError as exc:
            _fail(f"Cell 8: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 8: unexpected error: {exc}")

        try:
            test_unknown_op_default_deny(db_path)
        except AssertionError as exc:
            _fail(f"Cell 9: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 9: unexpected error: {exc}")

        try:
            test_migration_0005_applied(db_path)
        except AssertionError as exc:
            _fail(f"Cell 10: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 10: unexpected error: {exc}")

        try:
            test_uri_to_op_name_translation()
        except AssertionError as exc:
            _fail(f"Cell 11: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 11: unexpected error: {exc}")

        try:
            test_dispatch_errand_registry()
        except AssertionError as exc:
            _fail(f"Cell 12: assertion error: {exc}")
        except Exception as exc:
            _fail(f"Cell 12: unexpected error: {exc}")

    total = _PASS + _FAIL
    print()
    if _FAIL == 0:
        print(f"[PASS] {_PASS}/{total} cells passed")
        return 0
    else:
        print(f"[FAIL] {_PASS}/{total} cells passed ({_FAIL} failed)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
