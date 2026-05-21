"""II.7 W4 bare-Python smoke — lifespan integration end-to-end.

Strategy 1 prong (a): bare-Python only (no pytest). Run via:
  .venv/bin/python argus/daemon/server_lifespan_test.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import argus.daemon.audit_reader as _audit_reader_mod
import argus.daemon.server as _server_mod
from argus.daemon.audit_reader import verify_chain
from argus.permissions.rules import ResolvedRequest, evaluate, lookup_op
from argus.plugin.argus_internal_signals import _write_audit_row

_PASS = 0
_FAIL = 0


def _check(label: str, cond: bool) -> None:
    global _PASS, _FAIL
    if cond:
        print(f"  PASS  {label}")
        _PASS += 1
    else:
        print(f"  FAIL  {label}")
        _FAIL += 1


def _make_temp_audit_db() -> tuple[tempfile.TemporaryDirectory, Path]:  # type: ignore[type-arg]
    """Create temp DB with audit_log schema (0001+0007+0008+0009 combined)."""
    tmpdir: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()  # type: ignore[type-arg]
    db_path = Path(tmpdir.name) / "argus.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript("""
            CREATE TABLE audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                source TEXT NOT NULL,
                agent_id TEXT,
                plugin_id TEXT,
                event_type TEXT NOT NULL,
                details TEXT,
                actor_role TEXT,
                effective_sender TEXT,
                final_effective_sender_at_recipient TEXT,
                prev_row_hash TEXT,
                row_hash TEXT,
                message_id INTEGER
            );
        """)
    return tmpdir, db_path


# ── Cell 1: server.py lifespan structure + audit_reader importable ────────────
print("Cell 1: server.py lifespan structure present + audit_reader importable")
_check("argus.daemon.server imports OK", True)
_check("_async_main is callable", callable(_server_mod._async_main))  # type: ignore[attr-defined]
_check(
    "audit_reader W3 surface present (verify_chain + GENESIS + ChainBreak + compute_row_hash)",
    all(
        hasattr(_audit_reader_mod, sym)
        for sym in ("verify_chain", "GENESIS", "ChainBreak", "compute_row_hash")
    ),
)

# ── Cell 2: send_message_effective_sender in OP_RULE_REGISTRY ────────────────
print("\nCell 2: send_message_effective_sender registered in OP_RULE_REGISTRY")
_entry = lookup_op("send_message_effective_sender")
_check("send_message_effective_sender registered", _entry is not None)
if _entry is not None:
    _pred, _sub_code, _rule_class = _entry
    _check(
        "sub_code == SIBLING_PM_IMPERSONATION_FORBIDDEN",
        _sub_code == "SIBLING_PM_IMPERSONATION_FORBIDDEN",
    )

# ── Cell 3: verify_chain callable on empty chain; returns None ────────────────
print("\nCell 3: verify_chain returns None on empty audit_log")
_tmpdir3, _db3 = _make_temp_audit_db()
with sqlite3.connect(str(_db3)) as _conn3:
    _result3 = verify_chain(_conn3)
_check("verify_chain returns None on empty audit_log", _result3 is None)
_tmpdir3.cleanup()

# ── Cell 4: end-to-end ALLOW (CEO → pm-argus) ────────────────────────────────
print("\nCell 4: end-to-end ALLOW (caller_role=ceo, effective_sender_target=pm-argus)")
_cc4: dict = {
    "caller_session_id": "ceo-system-session",
    "caller_role": "ceo",
    "target_plugin_id": "hermes",
    "issued_at": time.time(),
    "hmac_signature": "",
}
_req4 = ResolvedRequest(
    op_name="send_message_effective_sender",
    caller_context=_cc4,  # type: ignore[arg-type]
    target_agent_id="pm-argus",
    relationship="ancestor",
    is_primary=True,
    is_direct_parent=False,
    break_glass_token_present=False,
    caller_agent_id="ceo-1",
    effective_sender_target="pm-argus",
)
_result4 = evaluate(_req4)
_check("evaluate(ceo-1 → pm-argus).allowed == True", _result4.allowed is True)
_check("evaluate(ceo-1 → pm-argus).sub_code is None", _result4.sub_code is None)

# ── Cell 5: end-to-end DENY (pm-argus → pm-hermes sibling impersonation) ─────
print("\nCell 5: end-to-end DENY (caller_role=pm, sibling-PM impersonation)")
_cc5: dict = {
    "caller_session_id": "pm-argus-session",
    "caller_role": "pm",
    "target_plugin_id": "hermes",
    "issued_at": time.time(),
    "hmac_signature": "",
}
_req5 = ResolvedRequest(
    op_name="send_message_effective_sender",
    caller_context=_cc5,  # type: ignore[arg-type]
    target_agent_id="pm-hermes",
    relationship="peer",
    is_primary=False,
    is_direct_parent=False,
    break_glass_token_present=False,
    caller_agent_id="pm-argus",
    effective_sender_target="pm-hermes",
)
_result5 = evaluate(_req5)
_check("evaluate(pm-argus → pm-hermes sibling).allowed == False", _result5.allowed is False)
_check(
    "sub_code == SIBLING_PM_IMPERSONATION_FORBIDDEN",
    _result5.sub_code == "SIBLING_PM_IMPERSONATION_FORBIDDEN",
)

# ── Cell 6: audit row 4-field write smoke ─────────────────────────────────────
print("\nCell 6: audit row 4-field write smoke (_write_audit_row + verify_chain intact)")
_tmpdir6: tempfile.TemporaryDirectory | None = None  # type: ignore[type-arg]
try:
    _tmpdir6, _db6 = _make_temp_audit_db()
    os.environ["ARGUS_DATA_DIR"] = _tmpdir6.name
    _write_audit_row(
        ts=1_000_000,
        source="plugin",
        agent_id="ceo-system",
        plugin_id="hermes",
        event_type="send_message_effective_sender",
        details='{"target": "pm-argus", "message_type": "TASK_ASSIGN"}',
        actor_role="ceo",
        effective_sender="pm-argus",
        final_effective_sender_at_recipient="pm-argus",
    )
    with sqlite3.connect(str(_db6)) as _conn6:
        _rows6 = _conn6.execute(
            "SELECT actor_role, effective_sender, final_effective_sender_at_recipient, row_hash "
            "FROM audit_log WHERE row_hash IS NOT NULL"
        ).fetchall()
    _check("1 chained row inserted", len(_rows6) == 1)
    if _rows6:
        _r6 = _rows6[0]
        _check("actor_role='ceo'", _r6[0] == "ceo")
        _check("effective_sender='pm-argus'", _r6[1] == "pm-argus")
        _check("final_effective_sender_at_recipient='pm-argus'", _r6[2] == "pm-argus")
        _check("row_hash non-empty (chain active)", bool(_r6[3]))
        with sqlite3.connect(str(_db6)) as _conn6v:
            _check("verify_chain intact after 1 row", verify_chain(_conn6v) is None)
finally:
    if _tmpdir6 is not None:
        _tmpdir6.cleanup()
    os.environ.pop("ARGUS_DATA_DIR", None)

# ── Cell 7: 3-row chain extension smoke ───────────────────────────────────────
print("\nCell 7: 3-row chain extension smoke (verify_chain intact after 3 rows)")
_tmpdir7: tempfile.TemporaryDirectory | None = None  # type: ignore[type-arg]
try:
    _tmpdir7, _db7 = _make_temp_audit_db()
    os.environ["ARGUS_DATA_DIR"] = _tmpdir7.name
    for _i in range(3):
        _write_audit_row(
            ts=2_000_000 + _i,
            source="plugin",
            agent_id="ceo-system",
            plugin_id="hermes",
            event_type="send_message_effective_sender",
            details=f'{{"seq": {_i}}}',
            actor_role="ceo",
            effective_sender="pm-argus",
            final_effective_sender_at_recipient="pm-argus",
        )
    with sqlite3.connect(str(_db7)) as _conn7:
        _count7 = _conn7.execute(
            "SELECT count(*) FROM audit_log WHERE row_hash IS NOT NULL"
        ).fetchone()[0]
        _chain7 = verify_chain(_conn7)
    _check("3 chained rows inserted", _count7 == 3)
    _check("verify_chain intact after 3 rows", _chain7 is None)
finally:
    if _tmpdir7 is not None:
        _tmpdir7.cleanup()
    os.environ.pop("ARGUS_DATA_DIR", None)

# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\n{_PASS}/{_PASS + _FAIL} PASS")
if _FAIL:
    sys.exit(1)
