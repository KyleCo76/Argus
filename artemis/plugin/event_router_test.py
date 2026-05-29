"""Tests for argus/plugin/event_router.py and associated Phase-2 changes.

Script-mode: .venv/bin/python argus/plugin/event_router_test.py
All test_* functions called by main(). Each asserts on one acceptance-checklist item.

Event names are canonical per the V3 event-name table (2026-05-27).
Hold-eligible keys are the BASE <ns>.<action>; the router appends the phase.
"""

from __future__ import annotations

import asyncio
from typing import Any

from artemis.errors import RejectError
from artemis.plugin.event_router import (
    EventContext,
    EventRouter,
    ExitClosed,
    ExitOpen,
    FailMode,
    InstructionBuilder,
    InstructionType,
    OperatingInstruction,
    Timing,
    TransformerInstruction,
    _sort_name_key,
    _topic_matches,
    build_default_type_registry,
    create_event_router,
)
from artemis.plugin.manifest import EventsCapability, TopicSubscription

_HOLD_BASE = "workforce.crew"  # canonical hold_eligible base — router appends phase


def _make_router() -> EventRouter:
    return create_event_router(per_bus_timeout_seconds=10.0)


# ---------------------------------------------------------------------------
# test_passive_event_single_broadcast
# ---------------------------------------------------------------------------


def test_passive_event_single_broadcast() -> None:
    """Passive event → single fan-out; no Transformer hold."""
    router = _make_router()
    received: list[str] = []

    async def listener(ctx: EventContext) -> None:
        received.append(ctx.event_name)

    router.register_listener_callback("observer", "argus.session.idle", listener)
    asyncio.run(router.broadcast("argus.session.idle", {"session_id": "abc"}))

    assert received == ["argus.session.idle"], f"got {received}"
    assert "artemis.session.idle.requested" not in received


def test_passive_even_when_hold_eligible_but_no_transformers() -> None:
    """hold-eligible event with only Listeners → single broadcast, no two-phase."""
    router = _make_router()
    received: list[str] = []

    async def listener(ctx: EventContext) -> None:
        received.append(ctx.event_name)

    router.register_listener_callback("obs", _HOLD_BASE, listener)
    asyncio.run(router.broadcast(_HOLD_BASE, {"crew_name": "alpha"}))

    assert received == [_HOLD_BASE], f"got {received}"


# ---------------------------------------------------------------------------
# test_two_phase_weight_ordered_higher_last
# ---------------------------------------------------------------------------


def test_two_phase_weight_ordered_higher_last() -> None:
    """hold-eligible + Transformers → sequential, higher weight LAST (authoritative)."""
    router = _make_router()
    call_order: list[tuple[str, dict[str, Any]]] = []

    async def t_low(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        call_order.append(("low", dict(ctx.body)))
        return b.modify_action({"step": "low", "data": "from-low"})

    async def t_high(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        call_order.append(("high", dict(ctx.body)))
        return b.modify_action(
            {"step": "high", "prev_step": ctx.body.get("step"), "data": "from-high"}
        )

    router.register_transformer_callback(
        "plugin-a", _HOLD_BASE, t_low, weight=5, sort_name="aa-low"
    )
    router.register_transformer_callback(
        "plugin-b", _HOLD_BASE, t_high, weight=10, sort_name="aa-high"
    )

    succeeded_payload: dict[str, Any] = {}

    async def listener(ctx: EventContext) -> None:
        succeeded_payload.update(ctx.body)

    router.register_listener_callback("obs", f"{_HOLD_BASE}.succeeded", listener)
    asyncio.run(router.broadcast(_HOLD_BASE, {"original": True}))

    assert call_order[0][0] == "low", f"expected low first; got {call_order}"
    assert call_order[1][0] == "high", f"expected high second; got {call_order}"
    assert call_order[1][1].get("step") == "low", (
        f"high should see low's body; got {call_order[1][1]}"
    )
    committed = succeeded_payload.get("committed_body", {})
    assert committed.get("step") == "high", (
        f"authoritative body wrong; got {committed}"
    )


# ---------------------------------------------------------------------------
# test_sort_name_tiebreak_deterministic
# ---------------------------------------------------------------------------


def test_sort_name_tiebreak_deterministic() -> None:
    """Ties in weight → sort_name Linux-.d convention: aa- < 88- < 99-."""
    call_order: list[str] = []

    async def t_aa(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        call_order.append("aa")
        return b.skip()

    async def t_88(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        call_order.append("88")
        return b.skip()

    async def t_99(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        call_order.append("99")
        return b.skip()

    router = _make_router()
    router.register_transformer_callback(
        "p1", _HOLD_BASE, t_aa, weight=5, sort_name="aa-first"
    )
    router.register_transformer_callback(
        "p2", _HOLD_BASE, t_88, weight=5, sort_name="88-second"
    )
    router.register_transformer_callback(
        "p3", _HOLD_BASE, t_99, weight=5, sort_name="99-third"
    )

    asyncio.run(router.broadcast(_HOLD_BASE, {}))
    assert call_order == ["aa", "88", "99"], (
        f"sort_name order wrong; expected aa→88→99 but got {call_order}"
    )


def test_sort_name_key_ordering() -> None:
    """Unit test: alpha prefix (0, ...) sorts before numeric prefix (1, ...)."""
    assert _sort_name_key("aa-first") == (0, "aa-first")
    assert _sort_name_key("88-second") == (1, "88-second")
    assert _sort_name_key("99-third") == (1, "99-third")
    assert _sort_name_key("aa-first") < _sort_name_key("88-second")
    assert _sort_name_key("88-second") < _sort_name_key("99-third")


# ---------------------------------------------------------------------------
# test_transformer_fail_open_throw
# ---------------------------------------------------------------------------


def test_transformer_fail_open_throw() -> None:
    """Transformer throws → fail-open: skip mods, proceed, plugin flagged."""
    router = _make_router()

    async def bad_t(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        raise RuntimeError("deliberate crash")

    async def good_t(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        return b.modify_action({"applied_by": "good"})

    router.register_transformer_callback(
        "bad-plugin", _HOLD_BASE, bad_t,
        weight=5, sort_name="50-bad", fail_mode=FailMode.OPEN,
    )
    router.register_transformer_callback(
        "good-plugin", _HOLD_BASE, good_t, weight=10, sort_name="99-good"
    )

    succeeded: list[dict[str, Any]] = []

    async def listener(ctx: EventContext) -> None:
        succeeded.append(dict(ctx.body))

    router.register_listener_callback("obs", f"{_HOLD_BASE}.succeeded", listener)
    asyncio.run(router.broadcast(_HOLD_BASE, {"original": True}))

    assert succeeded, "expected .succeeded event after fail-open crash"
    committed = succeeded[0].get("committed_body", {})
    assert committed.get("applied_by") == "good", (
        f"good transformer should still run after bad crashes; got {committed}"
    )
    stats = router.get_plugin_stats("bad-plugin")
    assert stats is not None and stats.flagged, "bad-plugin should be flagged after crash"


def test_transformer_fail_open_timeout() -> None:
    """Transformer timeout → fail-open: proceed, plugin flagged."""
    router = _make_router()

    async def slow_t(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        await asyncio.sleep(10)
        return b.skip()

    router.register_transformer_callback(
        "slow-plugin", _HOLD_BASE, slow_t,
        weight=5, sort_name="50-slow", timeout_seconds=0.01,
    )

    succeeded: list[bool] = []

    async def listener(ctx: EventContext) -> None:
        succeeded.append(True)

    router.register_listener_callback("obs", f"{_HOLD_BASE}.succeeded", listener)
    asyncio.run(router.broadcast(_HOLD_BASE, {}))

    assert succeeded, "expected .succeeded after timeout with fail-open"
    stats = router.get_plugin_stats("slow-plugin")
    assert stats is not None and stats.flagged, "slow-plugin should be flagged after timeout"


# ---------------------------------------------------------------------------
# test_transformer_fail_closed
# ---------------------------------------------------------------------------


def test_transformer_fail_closed() -> None:
    """Transformer with fail-CLOSED crashes → action blocked (.rejected fired)."""
    router = _make_router()

    async def security_gate(ctx: EventContext, b: InstructionBuilder) -> ExitClosed:
        raise RuntimeError("crash in security gate")

    router.register_transformer_callback(
        "sec-plugin", _HOLD_BASE, security_gate,
        weight=5, sort_name="50-sec", fail_mode=FailMode.CLOSED,
    )

    rejected: list[dict[str, Any]] = []
    succeeded: list[bool] = []

    async def on_rejected(ctx: EventContext) -> None:
        rejected.append(dict(ctx.body))

    async def on_succeeded(ctx: EventContext) -> None:
        succeeded.append(True)

    router.register_listener_callback("obs", f"{_HOLD_BASE}.rejected", on_rejected)
    router.register_listener_callback("obs2", f"{_HOLD_BASE}.succeeded", on_succeeded)
    asyncio.run(router.broadcast(_HOLD_BASE, {"data": "sensitive"}))

    assert rejected, "fail-CLOSED crash should fire .rejected event"
    assert not succeeded, "fail-CLOSED crash must NOT commit action"


# ---------------------------------------------------------------------------
# test_transformer_context_no_delivery_handles
# ---------------------------------------------------------------------------


def test_transformer_context_no_delivery_handles() -> None:
    """EventContext and InstructionBuilder have NO delivery-primitive attributes."""
    ctx_captured: list[EventContext] = []
    builder_captured: list[InstructionBuilder] = []

    async def inspect_t(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        ctx_captured.append(ctx)
        builder_captured.append(b)
        return b.skip()

    router = _make_router()
    router.register_transformer_callback(
        "inspector", _HOLD_BASE, inspect_t, weight=5, sort_name="50"
    )
    asyncio.run(router.broadcast(_HOLD_BASE, {}))

    assert ctx_captured, "transformer should have been called"
    ctx = ctx_captured[0]
    builder = builder_captured[0]

    for attr in ("hermes_send", "bash", "send_keys", "bash_run", "send_message"):
        assert not hasattr(ctx, attr), f"EventContext must not expose {attr!r}"
    for attr in ("hermes_send", "bash", "send_keys", "bash_run"):
        assert not hasattr(builder, attr), f"InstructionBuilder must not expose {attr!r}"

    try:
        ctx.body["new_key"] = "should_fail"  # type: ignore[index]
        assert False, "EventContext.body must be immutable"
    except TypeError:
        pass


# ---------------------------------------------------------------------------
# test_enriched_event_executed_payload
# ---------------------------------------------------------------------------


def test_enriched_event_executed_payload() -> None:
    """Listener on .succeeded receives the enriched EventExecutedPayload."""
    router = _make_router()

    async def t1(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        return b.modify_action({"enriched": True})

    router.register_transformer_callback(
        "plugin-x", _HOLD_BASE, t1, weight=5, sort_name="50"
    )

    payload_received: list[dict[str, Any]] = []

    async def on_succeeded(ctx: EventContext) -> None:
        payload_received.append(dict(ctx.body))

    router.register_listener_callback("obs", f"{_HOLD_BASE}.succeeded", on_succeeded)
    asyncio.run(router.broadcast(_HOLD_BASE, {"original": 1}))

    assert payload_received, "listener on .succeeded not called"
    body = payload_received[0]
    executed = body.get("executed", {})

    assert "action_committed" in executed
    assert executed["action_committed"] is True
    assert "instructions_run" in executed
    assert "per_instruction_outcome" in executed
    assert executed.get("aborted_reason") is None
    assert body.get("committed_body", {}).get("enriched") is True


# ---------------------------------------------------------------------------
# test_listener_exception_silently_dropped
# ---------------------------------------------------------------------------


def test_listener_exception_silently_dropped() -> None:
    """Listener that raises must not stall siblings or break the router."""
    router = _make_router()
    second_called: list[bool] = []

    async def bad_listener(ctx: EventContext) -> None:
        raise ValueError("listener crash")

    async def good_listener(ctx: EventContext) -> None:
        second_called.append(True)

    router.register_listener_callback("bad", "argus.session.idle", bad_listener)
    router.register_listener_callback("good", "argus.session.idle", good_listener)

    asyncio.run(router.broadcast("argus.session.idle", {}))
    assert second_called, "good listener should run despite bad listener crashing"


# ---------------------------------------------------------------------------
# test_reserved_instruction_types_validation_reject
# ---------------------------------------------------------------------------


def test_reserved_instruction_types_validation_reject() -> None:
    """Transformer returning a reserved type → RejectError raised."""
    for reserved_type in (
        InstructionType.HERMES_SEND,
        InstructionType.BASH_RUN,
        InstructionType.ADD_AUDIT_TAG,
    ):
        async def run_reserved(itype: InstructionType = reserved_type) -> None:
            rr = _make_router()

            async def _t(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
                return OperatingInstruction(
                    instruction=TransformerInstruction(
                        type=itype, timing=Timing.BEFORE_COMMIT, payload={}
                    )
                )

            rr.register_transformer_callback(
                "p", _HOLD_BASE, _t, weight=5, sort_name="50"
            )
            await rr.broadcast(_HOLD_BASE, {})

        try:
            asyncio.run(run_reserved(reserved_type))
            assert False, f"expected RejectError for {reserved_type}"
        except RejectError as e:
            assert e.reason == "reserved_instruction_type", f"wrong reason: {e.reason}"


# ---------------------------------------------------------------------------
# test_self_reentry_breaker
# ---------------------------------------------------------------------------


def test_self_reentry_breaker() -> None:
    """Plugin re-entered >3× in one causal chain → reject + argus.breaker.tripped."""
    router = _make_router()
    breaker_events: list[dict[str, Any]] = []

    async def reentrant_t(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        return b.modify_action({"x": 1})

    async def on_breaker(ctx: EventContext) -> None:
        breaker_events.append(dict(ctx.body))

    router.register_listener_callback("mon", "argus.breaker.tripped", on_breaker)
    router.register_transformer_callback(
        "reentrant-plugin", _HOLD_BASE, reentrant_t, weight=5, sort_name="50"
    )

    # Simulate >3 invocations on the SAME trace_id (same causal chain)
    trace_id = "test-chain-abc123"

    async def simulate_reentries() -> None:
        for _ in range(5):
            await router._dispatch(trace_id, _HOLD_BASE, {}, "argus")  # type: ignore[attr-defined]

    asyncio.run(simulate_reentries())

    assert breaker_events, (
        "expected argus.breaker.tripped to fire after >3 re-entries"
    )
    assert any(e.get("plugin_id") == "reentrant-plugin" for e in breaker_events), (
        f"breaker event should name plugin; got {breaker_events}"
    )


# ---------------------------------------------------------------------------
# test_manifest_rejects_malformed_declarations
# ---------------------------------------------------------------------------


def test_manifest_rejects_malformed_declarations() -> None:
    """EventsCapability rejects malformed topic declarations."""
    import pydantic

    cases_that_fail = [
        # Transformer without weight
        dict(topic="workforce.crew", mode="transformer", sort_name="50-foo"),
        # Transformer without sort_name
        dict(topic="workforce.crew", mode="transformer", weight=10),
        # Listener with weight
        dict(topic="argus.session.idle", mode="listener", weight=5),
        # Listener with sort_name
        dict(topic="argus.session.idle", mode="listener", sort_name="50-foo"),
    ]

    for kwargs in cases_that_fail:
        try:
            TopicSubscription(**kwargs)  # type: ignore[arg-type]
            assert False, f"expected ValidationError for {kwargs}"
        except pydantic.ValidationError:
            pass

    # Valid declarations
    cap = EventsCapability(type="events", subscriptions=[
        TopicSubscription(
            topic="workforce.crew", mode="transformer",
            weight=10, sort_name="50-guard",
        ),
        TopicSubscription(topic="argus.session.idle", mode="listener"),
    ])
    assert len(cap.subscriptions) == 2


# ---------------------------------------------------------------------------
# test_wildcard_firehose_subscription
# ---------------------------------------------------------------------------


def test_wildcard_firehose_subscription() -> None:
    """Wildcard subscriptions (* and *.*.failed) match multiple event names."""
    router = _make_router()
    all_events: list[str] = []
    failed_events: list[str] = []

    async def catch_all(ctx: EventContext) -> None:
        all_events.append(ctx.event_name)

    async def catch_failed(ctx: EventContext) -> None:
        failed_events.append(ctx.event_name)

    router.register_listener_callback("firehose", "*", catch_all)
    router.register_listener_callback("failures", "*.*.failed", catch_failed)

    asyncio.run(router.broadcast("argus.session.idle", {}))
    asyncio.run(router.broadcast("argus.plugin.failed", {}))
    asyncio.run(router.broadcast("hermes.message.failed", {}))

    assert "argus.session.idle" in all_events, f"firehose missed session.idle; got {all_events}"
    assert "argus.plugin.failed" in all_events, f"firehose missed plugin.failed; got {all_events}"
    assert "hermes.message.failed" in failed_events, (
        f"*.*.failed missed hermes.message.failed; got {failed_events}"
    )


def test_topic_matches_patterns() -> None:
    """Unit test for _topic_matches() pattern matching."""
    assert _topic_matches("*", "argus.session.idle")
    assert _topic_matches("*", "hermes.message.succeeded")
    assert _topic_matches("hermes.*", "hermes.message.succeeded")
    assert _topic_matches("hermes.*", "hermes.message.read")
    assert not _topic_matches("hermes.*", "argus.session.idle")
    assert _topic_matches("*.*.failed", "hermes.message.failed")
    assert _topic_matches("*.*.failed", "workforce.crew.failed")
    assert not _topic_matches("*.*.failed", "hermes.failed")
    assert _topic_matches("workforce.crew.requested", "workforce.crew.requested")
    assert not _topic_matches("workforce.crew.requested", "workforce.crew.removed")


# ---------------------------------------------------------------------------
# test_per_plugin_stats_tracking
# ---------------------------------------------------------------------------


def test_per_plugin_stats_tracking() -> None:
    """Router records per-plugin response-time stats."""
    router = _make_router()

    async def t(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        return b.skip()

    router.register_transformer_callback(
        "stat-plugin", _HOLD_BASE, t, weight=5, sort_name="50"
    )
    asyncio.run(router.broadcast(_HOLD_BASE, {}))
    asyncio.run(router.broadcast(_HOLD_BASE, {}))

    stats = router.get_plugin_stats("stat-plugin")
    assert stats is not None, "no stats recorded for stat-plugin"
    assert stats.total_invocations == 2, f"expected 2; got {stats.total_invocations}"
    assert stats.total_duration_ms >= 0
    assert stats.max_duration_ms >= 0
    assert not stats.flagged


# ---------------------------------------------------------------------------
# test_trace_id_envelope
# ---------------------------------------------------------------------------


def test_trace_id_envelope() -> None:
    """Every event context carries a trace_id, timestamp, emitter, event_name."""
    router = _make_router()
    trace_ids: list[str] = []

    async def listener(ctx: EventContext) -> None:
        trace_ids.append(ctx.trace_id)
        assert ctx.timestamp > 0
        assert ctx.emitter == "argus"
        assert ctx.event_name

    router.register_listener_callback("tracer", "argus.session.idle", listener)
    asyncio.run(router.broadcast("argus.session.idle", {}))

    assert len(trace_ids) == 1 and len(trace_ids[0]) > 0


# ---------------------------------------------------------------------------
# test_each_transformer_sees_prior_mods
# ---------------------------------------------------------------------------


def test_each_transformer_sees_prior_mods() -> None:
    """Each successive Transformer sees cumulative modifications from prior ones."""
    router = _make_router()
    bodies_seen: list[dict[str, Any]] = []

    async def t1(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        bodies_seen.append(dict(ctx.body))
        return b.modify_action({"step1": True, "value": 1})

    async def t2(ctx: EventContext, b: InstructionBuilder) -> OperatingInstruction:
        bodies_seen.append(dict(ctx.body))
        return b.modify_action({"step1": ctx.body.get("step1"), "step2": True, "value": 2})

    async def t3(ctx: EventContext, b: InstructionBuilder) -> ExitOpen:
        bodies_seen.append(dict(ctx.body))
        return b.skip()

    router.register_transformer_callback("p1", _HOLD_BASE, t1, weight=1, sort_name="10")
    router.register_transformer_callback("p2", _HOLD_BASE, t2, weight=2, sort_name="20")
    router.register_transformer_callback("p3", _HOLD_BASE, t3, weight=3, sort_name="30")

    asyncio.run(router.broadcast(_HOLD_BASE, {"initial": True}))

    assert len(bodies_seen) == 3, f"expected 3 captures; got {len(bodies_seen)}"
    assert bodies_seen[0].get("initial") is True
    assert bodies_seen[1].get("step1") is True
    assert bodies_seen[2].get("step2") is True


# ---------------------------------------------------------------------------
# test_reject_fires_rejected_event
# ---------------------------------------------------------------------------


def test_reject_fires_rejected_event() -> None:
    """Transformer ExitClosed → .rejected fired; .succeeded not fired."""
    router = _make_router()
    rejected_received: list[dict[str, Any]] = []
    succeeded_received: list[bool] = []

    async def gate(ctx: EventContext, b: InstructionBuilder) -> ExitClosed:
        return b.reject("blocked_by_policy")

    async def on_rejected(ctx: EventContext) -> None:
        rejected_received.append(dict(ctx.body))

    async def on_succeeded(ctx: EventContext) -> None:
        succeeded_received.append(True)

    router.register_transformer_callback(
        "gate-plugin", _HOLD_BASE, gate, weight=5, sort_name="50"
    )
    router.register_listener_callback("rej", f"{_HOLD_BASE}.rejected", on_rejected)
    router.register_listener_callback("succ", f"{_HOLD_BASE}.succeeded", on_succeeded)

    asyncio.run(router.broadcast(_HOLD_BASE, {"data": 42}))

    assert rejected_received, "rejected listener should be called"
    assert not succeeded_received, ".succeeded must NOT fire when rejected"
    assert rejected_received[0].get("reason") == "blocked_by_policy"


# ---------------------------------------------------------------------------
# V2 compat: register_plugin_callback / unregister_plugin_callback
# ---------------------------------------------------------------------------


def test_v2_compat_subscribe_then_register_plugin_callback() -> None:
    """V2 compat (workforce-signals pattern): subscribe first, register_plugin_callback
    second → broadcast delivers to plugin-level callback with correct args."""
    router = _make_router()
    received: list[tuple[str, str, dict[str, Any]]] = []

    async def cb(plugin_id: str, event_topic: str, event_data: dict[str, Any]) -> None:
        received.append((plugin_id, event_topic, dict(event_data)))

    router.subscribe("signals", "session_stalled")
    router.subscribe("signals", "hermes.message_sent")
    router.register_plugin_callback("signals", cb)

    asyncio.run(router.broadcast("session_stalled", {"session_id": "s1"}))

    assert len(received) == 1, f"expected 1 delivery, got {received}"
    pid, topic, data = received[0]
    assert pid == "signals", f"wrong plugin_id: {pid}"
    assert topic == "session_stalled", f"wrong topic: {topic}"
    assert data == {"session_id": "s1"}, f"wrong data: {data}"


def test_v2_compat_register_then_subscribe_plugin_callback() -> None:
    """V2 compat (PluginSupervisor pattern): register_plugin_callback first,
    subscribe second → broadcast delivers (callback registered before topic wiring)."""
    router = _make_router()
    received: list[tuple[str, str, dict[str, Any]]] = []

    async def cb(plugin_id: str, event_topic: str, event_data: dict[str, Any]) -> None:
        received.append((plugin_id, event_topic, dict(event_data)))

    router.register_plugin_callback("sup-plugin", cb)
    router.subscribe("sup-plugin", "argus.session.idle")

    asyncio.run(router.broadcast("argus.session.idle", {"info": "test"}))

    assert len(received) == 1, f"expected 1 delivery, got {received}"
    assert received[0] == ("sup-plugin", "argus.session.idle", {"info": "test"})


def test_v2_compat_unregister_stops_delivery() -> None:
    """V2 compat: after unregister_plugin_callback, broadcast does NOT deliver
    to that plugin (subscription remains; callback is gone)."""
    router = _make_router()
    received: list[tuple[str, str, dict[str, Any]]] = []

    async def cb(plugin_id: str, event_topic: str, event_data: dict[str, Any]) -> None:
        received.append((plugin_id, event_topic, dict(event_data)))

    router.subscribe("p1", "argus.session.working")
    router.register_plugin_callback("p1", cb)

    asyncio.run(router.broadcast("argus.session.working", {"x": 1}))
    assert len(received) == 1, "expected delivery before unregister"

    router.unregister_plugin_callback("p1")
    asyncio.run(router.broadcast("argus.session.working", {"x": 2}))

    assert len(received) == 1, f"no delivery expected after unregister; got {received}"


# ---------------------------------------------------------------------------
# test_default_registry_counts (#19 Part D)
# ---------------------------------------------------------------------------


def test_default_registry_counts() -> None:
    """Verify canonical #19 post-cleanup counts: 26 passive / 8 hold_eligible.

    Confirms:
      - 3 dormant hermes.message/spawn/kill BASE keys removed from hold_eligible
      - 4 flat hermes.message.* names added to passive (taxonomy completeness)
      - No hermes.* base key remains hold_eligible
      - hermes.message.requested/.succeeded/.failed/.rejected are passive
    """
    reg = build_default_type_registry()
    entries = reg._entries

    passive_names = [e.name for e in entries if not e.hold_eligible]
    hold_names = [e.name for e in entries if e.hold_eligible]

    assert len(passive_names) == 26, (
        f"Expected 26 passive entries (#19 post-cleanup); got {len(passive_names)}: "
        f"{passive_names}"
    )
    assert len(hold_names) == 8, (
        f"Expected 8 hold_eligible entries (#19 post-cleanup); got {len(hold_names)}: "
        f"{hold_names}"
    )

    # Removed bases must NOT be in hold_eligible
    for removed in ("hermes.message", "hermes.spawn", "hermes.kill"):
        assert removed not in hold_names, (
            f"Dormant base {removed!r} must have been removed from hold_eligible"
        )

    # Flat hermes lifecycle names must be passive
    for flat in (
        "hermes.message.read",
        "hermes.message.requested",
        "hermes.message.succeeded",
        "hermes.message.failed",
        "hermes.message.rejected",
    ):
        assert flat in passive_names, (
            f"Flat observability name {flat!r} must be registered passive"
        )

    print(
        f"PASS default_registry_counts: {len(passive_names)} passive / "
        f"{len(hold_names)} hold_eligible"
    )


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main() -> int:
    tests = [
        test_passive_event_single_broadcast,
        test_passive_even_when_hold_eligible_but_no_transformers,
        test_two_phase_weight_ordered_higher_last,
        test_sort_name_tiebreak_deterministic,
        test_sort_name_key_ordering,
        test_transformer_fail_open_throw,
        test_transformer_fail_open_timeout,
        test_transformer_fail_closed,
        test_transformer_context_no_delivery_handles,
        test_enriched_event_executed_payload,
        test_listener_exception_silently_dropped,
        test_reserved_instruction_types_validation_reject,
        test_self_reentry_breaker,
        test_manifest_rejects_malformed_declarations,
        test_wildcard_firehose_subscription,
        test_topic_matches_patterns,
        test_per_plugin_stats_tracking,
        test_trace_id_envelope,
        test_each_transformer_sees_prior_mods,
        test_reject_fires_rejected_event,
        test_v2_compat_subscribe_then_register_plugin_callback,
        test_v2_compat_register_then_subscribe_plugin_callback,
        test_v2_compat_unregister_stops_delivery,
        test_default_registry_counts,
    ]

    passed = 0
    failed = 0
    for fn in tests:
        name = fn.__name__
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            import traceback
            print(f"  FAIL  {name}: {exc}")
            traceback.print_exc()
            failed += 1

    total = passed + failed
    print(f"\n{passed}/{total} PASS")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
