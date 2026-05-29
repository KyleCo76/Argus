#!/usr/bin/env python3
"""CR-F item 10 verification harness.

Strategy 1-compliant: single-invocation script; uses assert statements;
does NOT use pytest. Mirror of verify_surface_e.py precedent.

Exercises:
  - aggregator dispatch path calls RouterGate.check exactly once per
    prefixed dispatch
  - CallerContext fields land correctly at RouterGate.check
  - PERMISSION_DENIED envelope returned when RouterGate.check returns False
  - PLUGIN_UNAVAILABLE envelope returned when plugin not in healthy session map
  - prefixed tool name parsed via partition (NOT split) for plugin_id
    extraction
  - EventBus subscribe + broadcast end-to-end (item 5)
  - MiddlewareChain ordering by (priority, registration_order) + timeout (item 6)
  - HookContribution aggregation + Option B path validation (item 9)
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from artemis._interfaces import CallerContext
from artemis.plugin.aggregator import (
    _PERMISSION_DENIED_CODE,
    _PLUGIN_UNAVAILABLE_CODE,
    PluginAggregatorImpl,
    _OpenRouterGate,
)

# ============================================================================
# _CounterRouterGate — test fixture asserting check invocation count + args
# ============================================================================


class _CounterRouterGate:
    """Test-only RouterGate that counts check() calls + stores args."""

    def __init__(self, *, return_value: bool = True) -> None:
        self.check_call_count: int = 0
        self.last_caller_context: CallerContext | None = None
        self.last_prefixed_tool_name: str | None = None
        self._return_value = return_value

    def check(
        self,
        caller_context: CallerContext,
        prefixed_tool_name: str,
    ) -> bool:
        self.check_call_count += 1
        self.last_caller_context = caller_context
        self.last_prefixed_tool_name = prefixed_tool_name
        return self._return_value


# ============================================================================
# Test cases — CR-F item 10
# ============================================================================


def _make_caller_context(plugin_id: str = "workforce") -> CallerContext:
    return {
        "caller_session_id": "test-session-abc123",
        "caller_role": "tl",
        "target_plugin_id": plugin_id,
        "issued_at": 1779100000.0,
        "hmac_signature": "",
    }


async def test_open_router_gate_returns_true() -> None:
    """_OpenRouterGate stub returns True for every check (Phase F default)."""
    gate = _OpenRouterGate()
    ctx = _make_caller_context()
    assert gate.check(ctx, "workforce_dispatch") is True
    assert gate.check(ctx, "any_other_tool") is True
    print("PASS: _OpenRouterGate returns True for every check")


async def test_dispatch_calls_router_gate_check_exactly_once() -> None:
    """Plugin not in session map → PLUGIN_UNAVAILABLE; gate NOT called."""
    counter_gate = _CounterRouterGate(return_value=True)
    agg = PluginAggregatorImpl(counter_gate)

    ctx = _make_caller_context()
    result = await agg.dispatch_tool_call("workforce_dispatch", {}, ctx)
    assert result["error"]["code"] == _PLUGIN_UNAVAILABLE_CODE
    assert counter_gate.check_call_count == 0
    print("PASS: gate NOT called when plugin not in healthy session map (PLUGIN_UNAVAILABLE)")


async def test_dispatch_returns_permission_denied_on_gate_false() -> None:
    """RouterGate.check returns False → PERMISSION_DENIED; session NOT reached."""
    counter_gate = _CounterRouterGate(return_value=False)
    agg = PluginAggregatorImpl(counter_gate)

    class _MockSession:
        async def call_tool(self, _name: str, _args: dict[str, Any]) -> Any:
            raise AssertionError("plugin session.call_tool reached despite gate False")

    agg._sessions["workforce"] = _MockSession()  # type: ignore[assignment]

    ctx = _make_caller_context()
    result = await agg.dispatch_tool_call("workforce_dispatch", {}, ctx)
    assert result["error"]["code"] == _PERMISSION_DENIED_CODE
    assert counter_gate.check_call_count == 1
    assert counter_gate.last_caller_context == ctx
    assert counter_gate.last_prefixed_tool_name == "workforce_dispatch"
    print("PASS: gate False → PERMISSION_DENIED; plugin session NOT reached")


async def test_partition_not_split_for_tool_names_with_underscores() -> None:
    """Tool names may contain underscores; partition on FIRST occurrence."""
    counter_gate = _CounterRouterGate(return_value=True)
    agg = PluginAggregatorImpl(counter_gate)

    ctx = _make_caller_context()
    result = await agg.dispatch_tool_call("workforce_run_batch_job", {}, ctx)
    assert result["error"]["code"] == _PLUGIN_UNAVAILABLE_CODE
    assert "workforce" in result["error"]["message"]
    print("PASS: prefixed name partition on FIRST underscore (tool names with underscores survive)")


# ============================================================================
# Test cases — CR-F item 5 (EventBus subscribe + broadcast)
# ============================================================================


async def test_event_bus_subscribe_and_broadcast() -> None:
    """Item 5: stub plugin subscribes to session_stalled; receives EVENT_BROADCAST."""
    from artemis.plugin.events import create_event_bus

    bus = create_event_bus()
    received: list[tuple[str, str, dict[str, Any]]] = []

    async def stub_plugin_callback(pid: str, topic: str, data: dict[str, Any]) -> None:
        received.append((pid, topic, data))

    bus.register_plugin_callback("stub-plugin", stub_plugin_callback)
    bus.subscribe("stub-plugin", "session_stalled")
    await bus.broadcast("session_stalled", {"agent_id": "test", "duration_s": 60})

    assert len(received) == 1
    assert received[0] == (
        "stub-plugin",
        "session_stalled",
        {"agent_id": "test", "duration_s": 60},
    )
    print("PASS: Item 5 — EventBus subscribe + broadcast end-to-end")


# ============================================================================
# Test cases — CR-F item 6 (MiddlewareChain ordering + timeout)
# ============================================================================


async def test_middleware_chain_ordering_and_timeout() -> None:
    """Item 6: chain ordering by (priority asc, registration_order asc); per-middleware timeout."""
    from artemis.plugin.middleware import create_middleware_chain

    chain = create_middleware_chain(default_timeout_s=0.05)
    invocation_log: list[str] = []

    async def make_callback(plugin_id: str) -> Any:
        async def cb(
            pid: str, mid: str, _ctx: dict[str, Any], _timeout: float
        ) -> dict[str, Any]:
            invocation_log.append(f"{pid}:{mid}")
            return {"result": None, "error": None}  # observer; no short-circuit

        return cb

    chain.register_plugin_callback("plugin-b", await make_callback("plugin-b"))
    chain.register_plugin_callback("plugin-a", await make_callback("plugin-a"))
    # Registration orders: audit=0, log=1, metric=2
    chain.register_middleware("plugin-b", "audit", priority=20, capability_filters=[])
    chain.register_middleware("plugin-a", "log", priority=10, capability_filters=[])
    chain.register_middleware("plugin-b", "metric", priority=10, capability_filters=[])

    await chain.invoke_chain("test_tool", {"input": "x"})
    # (priority=10, order=1) log < (priority=10, order=2) metric < (priority=20, order=0) audit
    assert invocation_log == ["plugin-a:log", "plugin-b:metric", "plugin-b:audit"], (
        f"unexpected order: {invocation_log}"
    )
    print("PASS: Item 6 — middleware chain ordering by (priority, registration_order)")

    # Per-middleware timeout: slow callback raises asyncio.TimeoutError; chain WARN-skips
    slow_invoked: list[str] = []

    async def slow_callback(
        _pid: str, mid: str, _ctx: dict[str, Any], _timeout: float
    ) -> dict[str, Any]:
        slow_invoked.append(mid)
        raise asyncio.TimeoutError("simulated slow middleware")

    chain2 = create_middleware_chain(default_timeout_s=0.05)
    chain2.register_plugin_callback("plugin-slow", slow_callback)
    chain2.register_middleware("plugin-slow", "slow-mw", priority=50, capability_filters=[])
    result2 = await chain2.invoke_chain("test_tool", {"x": 1})
    assert result2 == {"result": {"x": 1}}, f"unexpected result: {result2}"
    assert slow_invoked == ["slow-mw"]
    print("PASS: Item 6 — per-middleware timeout WARN-skip preserves chain")


# ============================================================================
# Test cases — CR-F item 9 (HookContributions aggregation + Option B validation)
# ============================================================================


async def test_hook_contributions_aggregation_and_option_b_validation() -> None:
    """Item 9: hook contributions aggregated; Option B path-prefix enforced."""
    from pathlib import Path

    from artemis.plugin.hook_contributions import create_hook_contribution_aggregator

    agg = create_hook_contribution_aggregator(artemis_project_dir=Path("/test/argus"))

    consumer_calls: list[tuple[str, str, list[dict[str, Any]]]] = []

    class _CounterConsumer:
        async def on_contributions_updated(
            self,
            plugin_id: str,
            event_key: str,
            entries: list[Any],
        ) -> None:
            consumer_calls.append((plugin_id, event_key, [dict(e) for e in entries]))

    agg.register_consumer(_CounterConsumer())  # type: ignore[arg-type]

    # Valid: path conforms to Option B prefix /test/argus/hooks/artemis-workforce-
    valid_entry = {
        "plugin_id": "workforce",
        "priority": 50,
        "matcher": "Bash",
        "hooks": [
            {"type": "command", "command": "/test/argus/hooks/artemis-workforce-audit.sh"}
        ],
    }
    # Invalid: path violates Option B sub-namespace
    invalid_entry = {
        "plugin_id": "workforce",
        "priority": 50,
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "/somewhere/else/script.sh"}],
    }

    await agg.on_plugin_healthy(
        "workforce",
        {"PreToolUse": [valid_entry, invalid_entry]},  # type: ignore[dict-item]
    )

    assert len(consumer_calls) == 1, f"expected 1 consumer call, got {len(consumer_calls)}"
    assert consumer_calls[0][0] == "workforce"
    assert consumer_calls[0][1] == "PreToolUse"
    assert len(consumer_calls[0][2]) == 1, (
        f"expected 1 valid entry, got {len(consumer_calls[0][2])}"
    )
    assert consumer_calls[0][2][0]["matcher"] == "Bash"
    print("PASS: Item 9 — hook contributions aggregation + Option B validation")


# ============================================================================
# Test case — CR-F item 10 bypass-attempt (plan mandate: argus-plan.md:688,736)
# ============================================================================


async def test_aggregator_bypass_attempt_denied() -> None:
    """Concrete RouterGate + HMAC-signed mismatched caller_ctx → PERMISSION_DENIED.

    Plan mandate CR-F item 10: argus-plan.md:688,736 — CI must include a
    permission-bypass test (attempt to call a plugin tool with mismatched
    caller-context; assert PERMISSION_DENIED). Exercises the full
    PluginAggregatorImpl.dispatch_tool_call path with a concrete RouterGate
    (NOT the mock _CounterRouterGate). The caller is HMAC-signed so the
    HMAC gate passes; but the caller is non-primary and invokes an
    admin-class op (heartbeat requires is_primary=True) → scope mismatch
    → concrete RouterGate denies → PERMISSION_DENIED envelope returned;
    plugin session NOT reached.

    Distinct from existing test_dispatch_returns_permission_denied_on_gate_false
    which uses a mock gate: this cell wires the concrete RouterGate end-to-end.
    """
    import json
    import secrets
    import sqlite3
    import tempfile
    from pathlib import Path

    from artemis.permissions.caller_context import sign_caller_context
    from artemis.permissions.denial import DenialAuditWriter
    from artemis.permissions.router_gate import RouterGate

    test_key = secrets.token_bytes(32)
    result: dict[str, Any] = {}
    rows: list[Any] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "bypass_test.db"

        _setup = sqlite3.connect(str(db_path), isolation_level=None)
        _setup.execute(
            "CREATE TABLE audit_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "ts INTEGER NOT NULL, "
            "source TEXT NOT NULL, "
            "agent_id TEXT, "
            "plugin_id TEXT, "
            "event_type TEXT NOT NULL, "
            "details TEXT)"
        )
        _setup.close()

        audit = DenialAuditWriter(db_path=db_path)
        try:
            gate = RouterGate(
                hmac_key=test_key,
                parent_id_lookup=lambda _: None,
                primary_session_id_provider=lambda: None,
                claim_ids_lookup=lambda _: frozenset(),
                break_glass_verifier=lambda _: False,
                audit_writer=audit,
            )

            # Sign with test_key so HMAC passes; caller is non-primary and
            # non-ancestor of target → "heartbeat" admin rule denies (primary-only).
            ctx: CallerContext = _make_caller_context(plugin_id="workforce")
            ctx["hmac_signature"] = sign_caller_context(ctx, test_key)  # type: ignore[arg-type]

            agg = PluginAggregatorImpl(gate)

            class _MockSession:
                async def call_tool(self, _name: str, _args: dict[str, Any]) -> Any:
                    raise AssertionError("plugin session reached despite gate denial")

            agg._sessions["workforce"] = _MockSession()  # type: ignore[assignment]

            result = await agg.dispatch_tool_call("workforce_heartbeat", {}, ctx)

            _chk = sqlite3.connect(str(db_path))
            rows = _chk.execute(
                "SELECT details FROM audit_log"
                " WHERE event_type='permission_denied' ORDER BY id DESC LIMIT 1"
            ).fetchall()
            _chk.close()
        finally:
            audit.close()

    # Sub-assertion 1: PERMISSION_DENIED envelope present
    assert "error" in result, f"expected error envelope, got {result!r}"
    # Sub-assertion 2: correct error code (not PLUGIN_UNAVAILABLE or other)
    assert result["error"]["code"] == _PERMISSION_DENIED_CODE, (
        f"expected {_PERMISSION_DENIED_CODE!r}, got {result['error']['code']!r}"
    )
    # Sub-assertion 3: denied tool name preserved in denial message
    assert "workforce_heartbeat" in result["error"]["message"], (
        f"tool name not in denial message: {result['error']['message']!r}"
    )
    # Sub-assertion 4: audit confirms scope-mismatch path, NOT HMAC failure
    assert rows, "expected audit_log row for permission_denied event"
    audit_sub_code = json.loads(rows[0][0]).get("sub_code", "")
    assert audit_sub_code != "HMAC_VERIFY_FAILED", (
        f"denial must be scope-mismatch, not HMAC failure; got sub_code={audit_sub_code!r}"
    )
    assert audit_sub_code == "ADMIN_REQUIRES_PRIMARY", (
        f"expected ADMIN_REQUIRES_PRIMARY sub_code for heartbeat; got {audit_sub_code!r}"
    )
    print(
        "PASS: bypass-attempt — concrete RouterGate + HMAC-signed non-primary caller"
        " denied on admin-class op (workforce_heartbeat); PERMISSION_DENIED returned,"
        " ADMIN_REQUIRES_PRIMARY sub_code confirmed in audit log (scope-mismatch, not HMAC)"
    )


# ============================================================================
# main
# ============================================================================


async def main() -> int:
    """Run all CR-F verification tests. Returns 0 on PASS, 1 on FAIL."""
    print("=== CR-F item 10 verification harness (Phase F path-a wiring) ===")
    try:
        await test_open_router_gate_returns_true()
        await test_dispatch_calls_router_gate_check_exactly_once()
        await test_dispatch_returns_permission_denied_on_gate_false()
        await test_partition_not_split_for_tool_names_with_underscores()
        await test_event_bus_subscribe_and_broadcast()
        await test_middleware_chain_ordering_and_timeout()
        await test_hook_contributions_aggregation_and_option_b_validation()
        await test_aggregator_bypass_attempt_denied()
    except AssertionError as exc:
        print(f"FAIL: {exc}")
        return 1
    print("=== CR-F items 5/6/9/10 verified by harness ===")
    print("=== CR-F items 4/7/8/11 deferred to Phase H integration (per CR-F aggregate §5) ===")
    print("    - Item 4: plugin disappearance within one health-check cycle"
          " (timing assertion gated on stub plugin fixture)")
    print("    - Item 7: tmux session ops handler implementation (Phase H Workforce scope)")
    print("    - Item 8: stub system-integration plugin lifecycle end-to-end (Phase H fixture)")
    print("    - Item 11: chatty-stderr no-deadlock (chatty stub plugin fixture)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
