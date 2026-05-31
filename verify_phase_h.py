#!/usr/bin/env python3
"""Phase H workforce behavioral verification harness.

Single-invocation (NOT pytest) per Strategy 1 doctrine; mirrors
verify_phase_d.py / verify_phase_e.py / verify_phase_f.py at project root.

7 mandatory cells:
  1. WorkforceSignals instantiated — B1 evidence (start() + subscriptions)
  2. close_session_v15 target routing — B2 evidence (errand window)
  3. MA1 errand recursion deny — errand_rule blocks caller_role='errand'
  4. Signal A idle auto-close — session_stalled → errand close path
  5. Signal B complete prefix — hermes.message_sent 'complete:' → close path
  6. dispatch_errand / kill_errand round-trip — registry + tmux + teardown
  7. Three-layer injection — @<abs-path> Layer 1 reference in launch prompt

Run: python verify_phase_h.py
Exits 0 on all-pass, 1 on any failure.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
_log = logging.getLogger(__name__)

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
# Test infrastructure helpers
# ---------------------------------------------------------------------------


class _TrackingEventBus:
    """Mock EventBus that records subscribe + callback registrations + broadcasts."""

    def __init__(self) -> None:
        self.subscriptions: list[tuple[str, str]] = []
        self.callbacks: dict[str, Any] = {}
        self.broadcasts: list[tuple[str, dict[str, Any]]] = []

    def subscribe(self, plugin_id: str, topic: str) -> None:
        self.subscriptions.append((plugin_id, topic))

    def unsubscribe(self, plugin_id: str) -> None:
        pass

    def register_plugin_callback(self, plugin_id: str, callback: Any) -> None:
        self.callbacks[plugin_id] = callback

    def unregister_plugin_callback(self, plugin_id: str) -> None:
        self.callbacks.pop(plugin_id, None)

    async def broadcast(self, topic: str, data: dict[str, Any]) -> None:
        self.broadcasts.append((topic, data))


def _make_errands_db(tmpdir: str) -> Path:
    """Create a temp errands SQLite DB with the retention schema."""
    db_file = Path(tmpdir) / "errands.db"
    with sqlite3.connect(str(db_file)) as conn:
        conn.executescript(
            "CREATE TABLE errands ("
            "  errand_id    TEXT PRIMARY KEY,"
            "  parent_id    TEXT NOT NULL,"
            "  dispatched_at INTEGER NOT NULL,"
            "  status       TEXT NOT NULL"
            "    CHECK (status IN ('active','completed','failed')),"
            "  completed_at INTEGER,"
            "  signal_used  TEXT,"
            "  autopsy_path TEXT"
            ");"
            "CREATE INDEX idx_errands_status_completed_at"
            "    ON errands (status, completed_at);"
            "CREATE INDEX idx_errands_parent_id"
            "    ON errands (parent_id);"
        )
    return db_file


def _insert_errand(db_file: Path, errand_id: str, parent_id: str) -> None:
    with sqlite3.connect(str(db_file)) as conn:
        conn.execute(
            "INSERT INTO errands (errand_id, parent_id, dispatched_at, status)"
            " VALUES (?, ?, ?, 'active')",
            (errand_id, parent_id, int(time.time())),
        )


def _get_errand_status(db_file: Path, errand_id: str) -> str | None:
    with sqlite3.connect(str(db_file)) as conn:
        row = conn.execute(
            "SELECT status FROM errands WHERE errand_id=?", (errand_id,)
        ).fetchone()
    return str(row[0]) if row else None


# ===========================================================================
# Cell 1: WorkforceSignals instantiated — B1 evidence
# ===========================================================================


def _cell_1_workforce_signals_instantiated() -> None:
    """B1 evidence: WorkforceSignals constructed + start() called + subscriptions.

    Uses _TrackingEventBus to capture subscribe/register calls without needing
    a live EventBus or daemon socket. Verifies all three B1 signals from the
    CR-H REVISE verdict: session_stalled + hermes.message_sent subscriptions
    and the plugin callback registration.
    """
    asyncio.run(_cell_1_async())


async def _cell_1_async() -> None:
    from plugins.workforce.signals import _PLUGIN_ID, WorkforceSignals

    bus = _TrackingEventBus()
    signals = WorkforceSignals(bus)  # type: ignore[arg-type]
    await signals.start()

    topics = {t for pid, t in bus.subscriptions if pid == _PLUGIN_ID}

    if "session_stalled" in topics:
        _ok("Cell 1a: WorkforceSignals.start() registered session_stalled subscription (B1)")
    else:
        _fail("Cell 1a: session_stalled subscription missing after start()")

    if "hermes.message_sent" in topics:
        _ok("Cell 1b: WorkforceSignals.start() registered hermes.message_sent subscription (B1)")
    else:
        _fail("Cell 1b: hermes.message_sent subscription missing after start()")

    if _PLUGIN_ID in bus.callbacks:
        _ok("Cell 1c: WorkforceSignals.start() registered plugin callback (B1)")
    else:
        _fail("Cell 1c: plugin callback not registered after start()")


# ===========================================================================
# Cell 2: close_session_v15 tmux target routing — B2 evidence
# ===========================================================================


def _cell_2_close_session_v15_target() -> None:
    """B2 evidence: _close_session_v15 routes to correct errand window.

    Target format (per dispatch.py _get_pane_target + signals.py _close_session_v15):
      {parent_id}-errands:{errand_id[:8]}
    CR-H B2 blocker: close_session was routing to primary session instead of
    the errand window, leaving errand tmux windows open after signal fires.
    """
    import plugins.workforce.retention as _ret

    tmpdir = tempfile.mkdtemp(prefix="argus_test_ph_c2_")
    try:
        db_file = _make_errands_db(tmpdir)
        errand_id = "deadbeef-cafe-0000-0000-000000000000"
        parent_id = "pm-test-c2"
        _insert_errand(db_file, errand_id, parent_id)

        captured_args: list[list[str]] = []
        _orig_run = subprocess.run

        def _mock_subproc(args: Any, **kwargs: Any) -> Any:
            if isinstance(args, list):
                captured_args.append([str(a) for a in args])

            class _R:
                returncode = 1  # display-message: no pane_pid; kill-window: tolerated
                stdout = ""
                stderr = ""

            return _R()

        _orig_ret_db = _ret._db_path

        def _tmp_db() -> Path:
            return db_file

        _ret._db_path = _tmp_db  # type: ignore[method-assign]
        subprocess.run = _mock_subproc  # type: ignore[assignment]
        try:
            from plugins.workforce.signals import _close_session_v15
            result = _close_session_v15(errand_id)
        finally:
            subprocess.run = _orig_run  # type: ignore[assignment]
            _ret._db_path = _orig_ret_db  # type: ignore[method-assign]

        if result:
            _ok("Cell 2a: _close_session_v15 returned True (errand found, tmux attempted)")
        else:
            _fail("Cell 2a: _close_session_v15 returned False")

        kill_calls = [a for a in captured_args if len(a) >= 2 and a[1] == "kill-window"]
        expected_target = f"{parent_id}-errands:{errand_id[:8]}"
        if kill_calls:
            try:
                t_idx = kill_calls[0].index("-t") + 1
                actual_target = kill_calls[0][t_idx]
                if actual_target == expected_target:
                    _ok(
                        f"Cell 2b: kill-window routes to correct errand window"
                        f" {expected_target!r} (B2)"
                    )
                else:
                    _fail(
                        "Cell 2b: kill-window target mismatch (B2)",
                        f"expected {expected_target!r}, got {actual_target!r}",
                    )
            except (ValueError, IndexError) as exc:
                _fail("Cell 2b: could not parse kill-window args", str(exc))
        else:
            _fail("Cell 2b: no tmux kill-window call captured")

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ===========================================================================
# Cell 3: MA1 errand recursion deny
# ===========================================================================


def _cell_3_ma1_errand_recursion_deny() -> None:
    """MA1 evidence: errand_rule denies caller_role='errand' (recursion guard).

    MA1-INT landed (eed6d7c): caller_role is populated at runtime from the
    caller's session record in mcp_server.py. This cell tests the rule
    predicate directly (argus/permissions/rules.py:107) without needing
    a live RouterGate. Three sub-checks cover: deny path, worker allow, PM allow.
    """
    from artemis.permissions.rules import ResolvedRequest, errand_rule

    # MA1 deny: errand caller dispatching another errand
    errand_ctx: dict[str, Any] = {
        "caller_session_id": "test-errand-abc123",
        "caller_role": "errand",
        "target_plugin_id": "workforce",
        "issued_at": time.time(),
        "hmac_signature": "",
    }
    deny_req = ResolvedRequest(
        caller_context=errand_ctx,  # type: ignore[arg-type]
        target_agent_id="test-parent-xyz",
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    if not errand_rule(deny_req):
        _ok("Cell 3a: errand_rule denies caller_role='errand' (MA1 recursion guard)")
    else:
        _fail(
            "Cell 3a: errand_rule should deny errand caller",
            "errand_rule returned True for caller_role='errand'",
        )

    # Non-errand self-dispatch allowed
    worker_ctx: dict[str, Any] = {
        "caller_session_id": "test-worker-xyz",
        "caller_role": "worker",
        "target_plugin_id": "workforce",
        "issued_at": time.time(),
        "hmac_signature": "",
    }
    worker_req = ResolvedRequest(
        caller_context=worker_ctx,  # type: ignore[arg-type]
        target_agent_id="test-worker-xyz",
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    if errand_rule(worker_req):
        _ok("Cell 3b: errand_rule permits worker self-dispatch (non-errand caller)")
    else:
        _fail("Cell 3b: errand_rule incorrectly denied worker self-dispatch")

    # PM direct-parent dispatch allowed
    pm_ctx: dict[str, Any] = {
        "caller_session_id": "test-pm",
        "caller_role": "pm",
        "target_plugin_id": "workforce",
        "issued_at": time.time(),
        "hmac_signature": "",
    }
    pm_req = ResolvedRequest(
        caller_context=pm_ctx,  # type: ignore[arg-type]
        target_agent_id="test-errand-target",
        relationship="ancestor",
        is_primary=False,
        is_direct_parent=True,
        break_glass_token_present=False,
    )
    if errand_rule(pm_req):
        _ok("Cell 3c: errand_rule permits PM direct-parent kill/compact dispatch")
    else:
        _fail("Cell 3c: errand_rule incorrectly denied PM direct-parent dispatch")


# ===========================================================================
# Cell 4: Signal A — session_stalled idle auto-close
# ===========================================================================


def _cell_4_signal_a_stop_hook_idle() -> None:
    asyncio.run(_cell_4_async())


async def _cell_4_async() -> None:
    """Signal A: session_stalled with role='errand' + threshold>=30 → auto-close.

    Patches _close_session_v15 to avoid tmux; lets _atomic_claim run real
    against temp DB so the DB-update path is fully exercised. Verifies both
    the close call and the resulting status='completed' in the registry.
    """
    import plugins.workforce.retention as _ret
    import plugins.workforce.signals as _sig

    tmpdir = tempfile.mkdtemp(prefix="argus_test_ph_c4_")
    try:
        db_file = _make_errands_db(tmpdir)
        errand_id = "c4aaaaaa-0000-0000-0000-000000000000"
        errand_id2 = "c4bbbbbb-0000-0000-0000-000000000000"
        parent_id = "pm-signal-a-test"
        _insert_errand(db_file, errand_id, parent_id)
        _insert_errand(db_file, errand_id2, parent_id)

        close_calls: list[str] = []
        _orig_close = _sig._close_session_v15
        _orig_ret_db = _ret._db_path
        _orig_sig_db = _sig._db_path

        def _tmp_db() -> Path:
            return db_file

        def _mock_close(eid: str) -> bool:
            close_calls.append(eid)
            return True

        _ret._db_path = _tmp_db  # type: ignore[method-assign]
        _sig._db_path = _tmp_db  # type: ignore[method-assign]
        _sig._close_session_v15 = _mock_close  # type: ignore[assignment]
        try:
            from plugins.workforce.signals import WorkforceSignals

            # Sub-test A: qualifying errand (role=errand, threshold>=30)
            bus = _TrackingEventBus()
            signals = WorkforceSignals(bus)  # type: ignore[arg-type]
            await signals._on_signal_a(
                {"agent_id": errand_id, "role": "errand", "threshold_used_s": 35}
            )

            # Sub-test B: non-errand role → filtered (should not close)
            bus2 = _TrackingEventBus()
            signals2 = WorkforceSignals(bus2)  # type: ignore[arg-type]
            await signals2._on_signal_a(
                {"agent_id": errand_id2, "role": "worker", "threshold_used_s": 35}
            )
        finally:
            _ret._db_path = _orig_ret_db  # type: ignore[method-assign]
            _sig._db_path = _orig_sig_db  # type: ignore[method-assign]
            _sig._close_session_v15 = _orig_close  # type: ignore[assignment]

        if errand_id in close_calls:
            _ok("Cell 4a: Signal A idle path → close triggered for qualifying errand")
        else:
            _fail(
                "Cell 4a: Signal A did not trigger close for qualifying errand",
                f"close_calls={close_calls!r}",
            )

        if _get_errand_status(db_file, errand_id) == "completed":
            _ok("Cell 4b: Signal A: errand status='completed' after atomic claim")
        else:
            _fail(
                "Cell 4b: errand not 'completed' after Signal A",
                f"status={_get_errand_status(db_file, errand_id)!r}",
            )

        if errand_id2 not in close_calls:
            _ok("Cell 4c: Signal A: non-errand role correctly filtered (no close)")
        else:
            _fail("Cell 4c: Signal A triggered close for non-errand role (unexpected)")

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ===========================================================================
# Cell 5: Signal B — complete: prefix auto-close
# ===========================================================================


def _cell_5_signal_b_complete_prefix() -> None:
    asyncio.run(_cell_5_async())


async def _cell_5_async() -> None:
    """Signal B: hermes.message_sent with content.startswith('complete:') → close.

    v2-memo-5.4 landed (8d26508): content field populated on hermes.message_sent
    events. Verifies the full path: sender==registered errand, target==parent_id,
    content starts with 'complete:'. Also verifies non-'complete:' prefix filtered.
    """
    import plugins.workforce.retention as _ret
    import plugins.workforce.signals as _sig

    tmpdir = tempfile.mkdtemp(prefix="argus_test_ph_c5_")
    try:
        db_file = _make_errands_db(tmpdir)
        errand_id = "c5aaaaaa-0000-0000-0000-000000000000"
        errand_id2 = "c5bbbbbb-0000-0000-0000-000000000000"
        parent_id = "pm-signal-b-test"
        _insert_errand(db_file, errand_id, parent_id)
        _insert_errand(db_file, errand_id2, parent_id)

        close_calls: list[str] = []
        _orig_close = _sig._close_session_v15
        _orig_ret_db = _ret._db_path
        _orig_sig_db = _sig._db_path

        def _tmp_db() -> Path:
            return db_file

        def _mock_close(eid: str) -> bool:
            close_calls.append(eid)
            return True

        _ret._db_path = _tmp_db  # type: ignore[method-assign]
        _sig._db_path = _tmp_db  # type: ignore[method-assign]
        _sig._close_session_v15 = _mock_close  # type: ignore[assignment]
        try:
            from plugins.workforce.signals import WorkforceSignals

            # Sub-test A: complete: prefix → triggers close (v2-memo-5.4 content field)
            bus = _TrackingEventBus()
            signals = WorkforceSignals(bus)  # type: ignore[arg-type]
            await signals._on_signal_b(
                {
                    "sender": errand_id,
                    "target": parent_id,
                    "content": "complete: task finished successfully",
                }
            )

            # Sub-test B: non-complete: prefix → filtered
            bus2 = _TrackingEventBus()
            signals2 = WorkforceSignals(bus2)  # type: ignore[arg-type]
            await signals2._on_signal_b(
                {
                    "sender": errand_id2,
                    "target": parent_id,
                    "content": "status: still working on subtask 3",
                }
            )
        finally:
            _ret._db_path = _orig_ret_db  # type: ignore[method-assign]
            _sig._db_path = _orig_sig_db  # type: ignore[method-assign]
            _sig._close_session_v15 = _orig_close  # type: ignore[assignment]

        if errand_id in close_calls:
            _ok("Cell 5a: Signal B 'complete:' prefix → close triggered (v2-memo-5.4)")
        else:
            _fail(
                "Cell 5a: Signal B did not trigger close for 'complete:' message",
                f"close_calls={close_calls!r}",
            )

        if _get_errand_status(db_file, errand_id) == "completed":
            _ok("Cell 5b: Signal B: errand status='completed' after atomic claim")
        else:
            _fail(
                "Cell 5b: errand not 'completed' after Signal B",
                f"status={_get_errand_status(db_file, errand_id)!r}",
            )

        if errand_id2 not in close_calls:
            _ok("Cell 5c: Signal B: non-'complete:' content correctly filtered")
        else:
            _fail("Cell 5c: Signal B triggered close for non-'complete:' message (unexpected)")

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ===========================================================================
# Cell 6: dispatch_errand / kill_errand round-trip
# ===========================================================================


def _cell_6_dispatch_errand_kill_compact_round_trip() -> None:
    """dispatch_errand → registry insertion + tmux spawn; kill_errand → teardown.

    Patches subprocess.run to avoid real tmux, _ERRAND_WORKDIR_BASE +
    _AUTOPSY_DIR to temp dirs (avoids ~/.argus writes), and retention._db_path
    to temp SQLite. Verifies the full round-trip: dispatch returns active errand,
    registry shows active, tmux new-window was called, kill returns failed,
    registry shows failed.

    #52: dispatch_errand is now async; asyncio.run() wraps the call. The broker
    is mocked via _tool_shim._broker_override so get_broker().register() returns
    without a live Hermes server.
    """
    import plugins.workforce.dispatch as _dispatch
    import plugins.workforce.retention as _ret

    tmpdir = tempfile.mkdtemp(prefix="argus_test_ph_c6_")
    try:
        db_file = _make_errands_db(tmpdir)
        workdir_base = Path(tmpdir) / "errands_work"
        autopsy_dir = Path(tmpdir) / "autopsies"
        workdir_base.mkdir(parents=True, exist_ok=True)

        tmux_calls: list[list[str]] = []
        _orig_run = subprocess.run

        def _mock_subproc(args: Any, **kwargs: Any) -> Any:
            if isinstance(args, list):
                tmux_calls.append([str(a) for a in args])

            class _R:
                returncode = 0
                stdout = ""
                stderr = ""

            return _R()

        _orig_ret_db = _ret._db_path
        _orig_workdir = _dispatch._ERRAND_WORKDIR_BASE
        _orig_autopsy = _dispatch._AUTOPSY_DIR

        def _tmp_db() -> Path:
            return db_file

        _ret._db_path = _tmp_db  # type: ignore[method-assign]
        _dispatch._ERRAND_WORKDIR_BASE = workdir_base  # type: ignore[misc]
        _dispatch._AUTOPSY_DIR = autopsy_dir  # type: ignore[misc]
        subprocess.run = _mock_subproc  # type: ignore[assignment]

        # #52: dispatch_errand is async; inject a no-op async broker mock so
        # get_broker().register() succeeds without a live Hermes server.
        from unittest.mock import AsyncMock, MagicMock

        import plugins.hermes.tool_shim as _tool_shim
        _mock_broker = MagicMock()
        _mock_broker.register = AsyncMock(return_value=MagicMock())
        _orig_broker_override = _tool_shim._broker_override
        _tool_shim._broker_override = _mock_broker  # type: ignore[assignment]

        try:
            from artemis.permissions.rules import ResolvedRequest
            from plugins.workforce.dispatch import dispatch_errand, kill_errand

            caller_ctx: dict[str, Any] = {
                "caller_session_id": "pm-parent-c6",
                "caller_role": "pm",
                "target_plugin_id": "workforce",
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            resolved = ResolvedRequest(
                caller_context=caller_ctx,  # type: ignore[arg-type]
                target_agent_id="pm-parent-c6",
                relationship="self",
                is_primary=False,
                is_direct_parent=False,
                break_glass_token_present=False,
            )
            # #52: dispatch_errand is now async — wrap in asyncio.run()
            dispatch_result = asyncio.run(
                dispatch_errand(resolved, "test prompt for errand cell 6")
            )
            errand_id: str = dispatch_result.get("errand_id", "")

            kill_result = kill_errand(resolved, errand_id)
        finally:
            subprocess.run = _orig_run  # type: ignore[assignment]
            _ret._db_path = _orig_ret_db  # type: ignore[method-assign]
            _dispatch._ERRAND_WORKDIR_BASE = _orig_workdir  # type: ignore[misc]
            _dispatch._AUTOPSY_DIR = _orig_autopsy  # type: ignore[misc]
            _tool_shim._broker_override = _orig_broker_override  # type: ignore[assignment]

        if errand_id and dispatch_result.get("status") == "active":
            _ok(f"Cell 6a: dispatch_errand returned active errand ({errand_id[:8]}...)")
        else:
            _fail("Cell 6a: dispatch_errand returned unexpected result", str(dispatch_result))

        if _get_errand_status(db_file, errand_id) == "failed":
            _ok("Cell 6b: errand registry status='failed' after kill_errand teardown")
        else:
            _fail(
                "Cell 6b: errand not 'failed' after kill_errand",
                f"status={_get_errand_status(db_file, errand_id)!r}",
            )

        new_window_calls = [c for c in tmux_calls if "new-window" in c]
        if new_window_calls:
            _ok("Cell 6c: tmux new-window called during dispatch (errand pane spawned)")
        else:
            _fail(
                "Cell 6c: tmux new-window not called during dispatch",
                f"tmux ops seen: {[c[1] for c in tmux_calls if len(c) > 1]!r}",
            )

        if kill_result.get("status") == "failed":
            _ok("Cell 6d: kill_errand returned status='failed'")
        else:
            _fail("Cell 6d: kill_errand unexpected result", str(kill_result))

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ===========================================================================
# Cell 7: Three-layer injection — @<abs-path> Layer 1 reference
# ===========================================================================


def _cell_7_three_layer_injection() -> None:
    """Verify _build_launch_prompt produces all three sealed layers in order.

    Layer 1: @<abs-path>/instructions/errand-instructions.md (CC memory-include)
    Layer 2: === ARGUS LAUNCH CONTEXT === block with parent_agent_id/errand_id/dispatched_at
    Layer 3: user prompt verbatim (no transformation)

    Sealed at dispatch.py §2.2; verified here via smoke of _build_launch_prompt
    without spawning a tmux window.
    """
    from plugins.workforce.dispatch import (
        _ERRAND_INSTRUCTIONS_PATH,
        _build_launch_prompt,
    )

    parent_id = "pm-parent-c7"
    errand_id = "c7000000-0000-0000-0000-000000000000"
    prompt = "run the analysis task for cell 7"
    dispatched_at = "2026-05-20T12:00:00Z"

    launch_prompt = _build_launch_prompt(
        parent_agent_id=parent_id,
        errand_id=errand_id,
        dispatched_at=dispatched_at,
        prompt=prompt,
    )

    layer1_ref = f"@{_ERRAND_INSTRUCTIONS_PATH}"

    if layer1_ref in launch_prompt:
        _ok("Cell 7a: Layer 1 @<abs-path> reference present in launch prompt")
    else:
        _fail(
            "Cell 7a: Layer 1 @<abs-path> reference missing",
            f"expected {layer1_ref!r}",
        )

    if "=== ARGUS LAUNCH CONTEXT ===" in launch_prompt:
        _ok("Cell 7b: Layer 2 ARGUS LAUNCH CONTEXT marker present (sealed string)")
    else:
        _fail("Cell 7b: ARGUS LAUNCH CONTEXT marker missing from launch prompt")

    if f"parent_agent_id: {parent_id}" in launch_prompt:
        _ok("Cell 7c: Layer 2 parent_agent_id field present in launch context")
    else:
        _fail("Cell 7c: parent_agent_id field missing from Layer 2 context")

    if f"errand_id: {errand_id}" in launch_prompt:
        _ok("Cell 7d: Layer 2 errand_id field present in launch context")
    else:
        _fail("Cell 7d: errand_id field missing from Layer 2 context")

    if prompt in launch_prompt:
        _ok("Cell 7e: Layer 3 user prompt verbatim in launch prompt (no transformation)")
    else:
        _fail("Cell 7e: Layer 3 user prompt missing or transformed")

    try:
        idx1 = launch_prompt.index(layer1_ref)
        idx2 = launch_prompt.index("=== ARGUS LAUNCH CONTEXT ===")
        idx3 = launch_prompt.index(prompt)
        if idx1 < idx2 < idx3:
            _ok("Cell 7f: three-layer ordering correct: L1 < L2 < L3")
        else:
            _fail(
                "Cell 7f: layer ordering violation",
                f"L1@{idx1} L2@{idx2} L3@{idx3}",
            )
    except ValueError as exc:
        _fail("Cell 7f: could not locate all three layers in prompt", str(exc))


# ===========================================================================
# main
# ===========================================================================


def main() -> int:
    print("=== verify_phase_h.py: Phase H workforce behavioral harness ===")

    try:
        _cell_1_workforce_signals_instantiated()
    except Exception as exc:
        _fail("Cell 1: unexpected error", str(exc))

    try:
        _cell_2_close_session_v15_target()
    except Exception as exc:
        _fail("Cell 2: unexpected error", str(exc))

    try:
        _cell_3_ma1_errand_recursion_deny()
    except Exception as exc:
        _fail("Cell 3: unexpected error", str(exc))

    try:
        _cell_4_signal_a_stop_hook_idle()
    except Exception as exc:
        _fail("Cell 4: unexpected error", str(exc))

    try:
        _cell_5_signal_b_complete_prefix()
    except Exception as exc:
        _fail("Cell 5: unexpected error", str(exc))

    try:
        _cell_6_dispatch_errand_kill_compact_round_trip()
    except Exception as exc:
        _fail("Cell 6: unexpected error", str(exc))

    try:
        _cell_7_three_layer_injection()
    except Exception as exc:
        _fail("Cell 7: unexpected error", str(exc))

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
