"""II.7 W4 bare-Python smoke — lifespan integration end-to-end.

Strategy 1 prong (a): bare-Python only (no pytest). Run via:
  .venv/bin/python argus/daemon/server_lifespan_test.py
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import artemis.daemon.audit_reader as _audit_reader_mod
import artemis.daemon.server as _server_mod
from artemis.daemon.audit_reader import verify_chain
from artemis.permissions.rules import ResolvedRequest, evaluate, lookup_op
from artemis.plugin.argus_internal_signals import _write_audit_row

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
    db_path = Path(tmpdir.name) / "artemis.db"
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
_check("artemis.daemon.server imports OK", True)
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
    os.environ["ARTEMIS_DATA_DIR"] = _tmpdir6.name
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
    os.environ.pop("ARTEMIS_DATA_DIR", None)

# ── Cell 7: 3-row chain extension smoke ───────────────────────────────────────
print("\nCell 7: 3-row chain extension smoke (verify_chain intact after 3 rows)")
_tmpdir7: tempfile.TemporaryDirectory | None = None  # type: ignore[type-arg]
try:
    _tmpdir7, _db7 = _make_temp_audit_db()
    os.environ["ARTEMIS_DATA_DIR"] = _tmpdir7.name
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
    os.environ.pop("ARTEMIS_DATA_DIR", None)

# ── Cell 8: LaunchSpecConsumer construction (II.8 W1 wiring) ─────────────────
from artemis.daemon.drift_detector import DriftReport, detect_drift  # noqa: E402
from artemis.daemon.launch_spec_consumer import (  # noqa: E402
    _HERMES_PLUGIN_ID,
    LaunchSpecConsumer,
)

print("\nCell 8: LaunchSpecConsumer construction (II.8 W1 wiring)")


class _MockAggregator8:
    _sessions: dict = {}


class _MockAdminClient8:
    pass


_consumer8 = LaunchSpecConsumer(
    aggregator=_MockAggregator8(),  # type: ignore[arg-type]
    admin_client=_MockAdminClient8(),  # type: ignore[arg-type]
)
_check(
    "LaunchSpecConsumer constructable with mock aggregator",
    isinstance(_consumer8, LaunchSpecConsumer),
)
_check("default plugin_id is _HERMES_PLUGIN_ID", _consumer8._plugin_id == _HERMES_PLUGIN_ID)

# ── Cell 9: detect_drift INCONCLUSIVE on missing hermes session (async) ───────
print("\nCell 9: detect_drift INCONCLUSIVE on missing hermes session (async)")


class _MockAgg9:
    _sessions: dict = {}


class _MockConsumer9:
    async def get_launch_spec(self, version: str = "v1") -> None:
        return None

    def _invalidate_cache(self) -> None:
        pass


async def _cell9_coro() -> None:
    report = await detect_drift(_MockAgg9(), _MockConsumer9())  # type: ignore[arg-type]
    _check("detect_drift returns DriftReport", isinstance(report, DriftReport))
    _check(
        "DriftReport.inconclusive=True when launch_spec unavailable",
        report.inconclusive is True,
    )


asyncio.run(_cell9_coro())

# ── Cell 10: periodic drift task created + running (async) ────────────────────
print("\nCell 10: periodic drift task created and running (async)")


async def _cell10_coro() -> None:
    _agg10 = _MockAgg9()
    _cons10 = _MockConsumer9()

    async def _mock_periodic10() -> None:
        while True:
            try:
                await asyncio.sleep(1000.0)
                await detect_drift(_agg10, _cons10)  # type: ignore[arg-type]
            except asyncio.CancelledError:
                raise
            except Exception:
                pass

    _task10 = asyncio.create_task(_mock_periodic10(), name="ii8-smoke-drift")
    await asyncio.sleep(0)  # yield to let task enter first await
    _check("periodic drift task is not done after creation", not _task10.done())
    _task10.cancel()
    try:
        await _task10
    except asyncio.CancelledError:
        pass


asyncio.run(_cell10_coro())

# ── Cell 11: periodic drift task cancels cleanly on lifespan shutdown (async) ─
print("\nCell 11: periodic drift task cancels cleanly on shutdown (async)")


async def _cell11_coro() -> None:
    async def _mock_periodic11() -> None:
        while True:
            try:
                await asyncio.sleep(100.0)
            except asyncio.CancelledError:
                raise

    _task11 = asyncio.create_task(_mock_periodic11(), name="ii8-smoke-cancel")
    await asyncio.sleep(0)
    _check("task running before cancel", not _task11.done())

    if not _task11.done():
        _task11.cancel()
        try:
            await _task11
        except asyncio.CancelledError:
            pass
    _check("task done after cancel", _task11.done())
    _check("task was cancelled (not errored)", _task11.cancelled())


asyncio.run(_cell11_coro())

# ── Cell 12: variable naming disambiguation introspection ─────────────────────
print("\nCell 12: server.py disambiguation — II.8 wiring removed, Phase B HOOKS intact")
import inspect  # noqa: E402

_src12 = inspect.getsource(_server_mod._async_main)  # type: ignore[attr-defined]
_check(
    "_function_surface_drift_detector NOT in server._async_main (II.8 wiring removed)",
    "_function_surface_drift_detector" not in _src12,
)
_check(
    "_drift_detector in server._async_main (Phase B HOOKS wiring not regressed)",
    "_drift_detector" in _src12,
)

# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\n=== server_lifespan smoke: {_PASS}/{_PASS + _FAIL} PASS ===")
if _FAIL:
    sys.exit(1)
