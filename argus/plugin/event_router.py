"""Two-phase event-bus router — Artemis V3 Phase 2 Track A.

Sits IN FRONT of EventBusImpl.broadcast(); does NOT rewrite the broadcast core.

Passive events (or hold-eligible with only Listeners) → EventBusImpl.broadcast() path
  (concurrent fan-out, per-subscriber exception isolation, slow never stalls sibling).
Hold-eligible events with ≥1 Transformer → two-phase dispatch:
  1. Fire {topic}.requested → invoke Transformers weight-ordered, higher-weight LAST
  2. Apply modify_action / propagate reject / collect outcomes
  3. Fire {topic}.succeeded with enriched EventExecutedPayload to Listeners

Wildcard subscriptions (firehose) use fnmatch pattern matching (*=any chars incl. dots).

Event-name taxonomy: no-alias <ns>.<action>.<phase> per design doc §5.
Event names are canonical per the V3 event-name table (2026-05-27).

Self-reentry breaker: per-chain (trace_id) counter, NOT global. Plugin re-entered >3×
in one causal chain → reject its return-instruction + emit argus.breaker.tripped.

Fail-open (§4, D9): Transformer crash/timeout → skip mods, loud alert, flag plugin.
Fail-CLOSED opt-in per-transformer: crash/timeout → block action (ExitClosed).

Listener exceptions are silently dropped (WARN log) — matching EventBusImpl invariant.
"""

from __future__ import annotations

import asyncio
import fnmatch
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Union

from argus.errors import RejectError

_log = logging.getLogger(__name__)

# ── Event-name constants ──────────────────────────────────────────────────────

# PROVISIONAL: pm-artemis finalises the full event-name table at Wave-3 boundary.
# Workers MUST NOT hard-code these names; register via EventTypeRegistry.
_BREAKER_TRIPPED = "argus.breaker.tripped"


# ── Mode / instruction enums ──────────────────────────────────────────────────


class EventMode(str, Enum):
    LISTENER = "listener"
    TRANSFORMER = "transformer"


class InstructionType(str, Enum):
    MODIFY_ACTION = "modify_action"
    REJECT = "reject"
    HERMES_SEND = "hermes_send"       # V4 reserved — raises RejectError in V3
    BASH_RUN = "bash_run"             # V4 reserved — raises RejectError in V3
    ADD_AUDIT_TAG = "add_audit_tag"   # V4 reserved — raises RejectError in V3


class Timing(str, Enum):
    BEFORE_COMMIT = "before_commit"
    AFTER_COMMIT = "after_commit"


class FailMode(str, Enum):
    OPEN = "open"      # crash/timeout → skip (default; availability-first)
    CLOSED = "closed"  # crash/timeout → block action (security-critical gates)


_RESERVED_TYPES: frozenset[InstructionType] = frozenset({
    InstructionType.HERMES_SEND,
    InstructionType.BASH_RUN,
    InstructionType.ADD_AUDIT_TAG,
})

_REENTRY_LIMIT = 3  # >3 trips the breaker within one causal chain


# ── Typed instruction schema ──────────────────────────────────────────────────


@dataclass
class TransformerInstruction:
    """Typed instruction returned by a Transformer. V3 implements modify_action +
    reject only; reserved types raise RejectError at validation."""
    type: InstructionType
    timing: Timing
    payload: dict[str, Any]


# ── Three possible Transformer outcomes ──────────────────────────────────────


@dataclass
class OperatingInstruction:
    """Transformer modifies the action. Must carry type=MODIFY_ACTION (validated)."""
    instruction: TransformerInstruction


@dataclass
class ExitClosed:
    """Transformer rejects/gates the action."""
    reason: str


@dataclass
class ExitOpen:
    """Transformer skips — no modification."""


TransformerReturn = Union[OperatingInstruction, ExitClosed, ExitOpen]


# ── Callback types ────────────────────────────────────────────────────────────


TransformerCallback = Callable[
    ["EventContext", "InstructionBuilder"],
    Awaitable[TransformerReturn],
]
ListenerCallback = Callable[["EventContext"], Awaitable[None]]
PluginEventCallback = Callable[[str, str, dict[str, Any]], Awaitable[None]]
"""V2 compat callback type. Signature: (plugin_id, event_topic, event_data) -> None."""


# ── Event context (read-only, no delivery handles) ───────────────────────────


@dataclass(frozen=True)
class EventContext:
    """Read-only event context supplied to Transformers and Listeners.

    Transformers receive this + InstructionBuilder. They are given NO delivery-
    primitive handles (no Hermes-send, bash, or send-keys). Side-effects ONLY
    via returned typed instructions; Artemis is sole executor."""
    trace_id: str
    event_name: str
    emitter: str
    timestamp: float
    body: MappingProxyType  # type: ignore[type-arg]  # immutable body view


# ── Instruction builder (Transformer's only write surface) ────────────────────


class InstructionBuilder:
    """Constructs Transformer return values. The ONLY write surface available to
    Transformers — no delivery primitives exist on this object."""

    def modify_action(self, payload: dict[str, Any]) -> OperatingInstruction:
        """Return a modify_action instruction replacing the current event body."""
        instr = TransformerInstruction(
            type=InstructionType.MODIFY_ACTION,
            timing=Timing.BEFORE_COMMIT,
            payload=payload,
        )
        return OperatingInstruction(instruction=instr)

    def reject(self, reason: str) -> ExitClosed:
        """Return an exit-closed instruction blocking the action."""
        return ExitClosed(reason=reason)

    def skip(self) -> ExitOpen:
        """Return an exit-open instruction (no-op)."""
        return ExitOpen()


# ── Event envelope ────────────────────────────────────────────────────────────


@dataclass
class EventEnvelope:
    """Common envelope on every event: trace_id threads the causal chain."""
    trace_id: str
    timestamp: float
    emitter: str
    event_name: str
    body: dict[str, Any]


# ── Enriched .succeeded payload ───────────────────────────────────────────────


@dataclass
class EventExecutedPayload:
    """Carried by the {topic}.succeeded event. A Listener subscribes to
    {topic}.succeeded and inspects this — no bespoke approval surface."""
    action_committed: bool
    instructions_run: list[dict[str, Any]]
    per_instruction_outcome: dict[str, Any]
    aborted_reason: str | None = None


# ── Per-plugin stats ──────────────────────────────────────────────────────────


@dataclass
class PluginStatsEntry:
    """Rolling per-plugin response-time stats. Feeds the timeout bound and
    surfaces slow/bad plugins (queryable; may emit diagnostics)."""
    plugin_id: str
    total_invocations: int = 0
    total_duration_ms: float = 0.0
    max_duration_ms: float = 0.0
    last_duration_ms: float = 0.0
    flagged: bool = False  # set on crash/timeout

    @property
    def mean_duration_ms(self) -> float:
        if self.total_invocations == 0:
            return 0.0
        return self.total_duration_ms / self.total_invocations


# ── Event-type registry ───────────────────────────────────────────────────────


@dataclass
class EventTypeInfo:
    name: str
    hold_eligible: bool  # False = passive


class EventTypeRegistry:
    """Central registry: each event name declared passive or hold_eligible.

    Supports exact names and fnmatch patterns. Unknown events default to passive
    (safe default; do NOT block unrecognised events)."""

    def __init__(self) -> None:
        self._entries: list[EventTypeInfo] = []

    def register(self, name: str, *, hold_eligible: bool) -> None:
        for e in self._entries:
            if e.name == name:
                e.hold_eligible = hold_eligible
                return
        self._entries.append(EventTypeInfo(name=name, hold_eligible=hold_eligible))

    def is_hold_eligible(self, event_name: str) -> bool:
        for e in self._entries:
            if e.name == event_name or fnmatch.fnmatch(event_name, e.name):
                return e.hold_eligible
        return False  # unknown → passive (safe default)


def build_default_type_registry() -> EventTypeRegistry:
    """Pre-populate the registry with known V3 events per design doc §5.
    Call-lifecycle events are hold_eligible (BASE <ns>.<action> — router appends phase);
    state-change/notification events are passive (FULL names — emitted directly).
    Implements the canonical event-name table (Option-A base-key convention)."""
    reg = EventTypeRegistry()
    passive = [
        "hermes.message.read",
        "argus.session.registered",
        "argus.session.idle",
        "argus.session.working",
        "argus.session.stalled",
        "argus.session.ctx_changed",
        "argus.session.deregistered",
        "argus.session.launch_failed",
        "argus.alert.emitted",
        "argus.breaker.tripped",
        "argus.plugin.failed",
        "argus.budget.threshold_crossed",
        "artemis.timer.registered",
        "artemis.timer.fired",
        "artemis.timer.cancelled",
        "artemis.timer.caught_up",
        "artemis.bash.queued",
        "artemis.config.reloaded",
        "artemis.schedule.fired",
        "artemis.schedule.cancelled",
        "workforce.crewmate.removed",
        "workforce.errand.auto_closed",
    ]
    hold_eligible = [
        # ⚠️ DORMANT base keys (CEO R1 / see #19): the Argus-Hermes plugin emits
        # hermes.* as FLAT full-names (hermes.message.succeeded/.read/…) and gates
        # INLINE — it does NOT call broadcast("hermes.message"/…). These bases are
        # therefore NEVER two-phase-dispatched here: a transformer registered on base
        # hermes.message/spawn/kill will SILENTLY NEVER FIRE. Registered for taxonomy
        # completeness only; do NOT assume a gate here works until #19 resolves the
        # plugin-emit architecture. (Silent footgun → loud, per CEO ship-verdict R1.)
        "hermes.message",
        "hermes.spawn",
        "hermes.kill",
        "artemis.bash",
        "artemis.close",
        "artemis.relaunch",
        "artemis.schedule",
        "workforce.crew",
        "workforce.crewmate",
        "workforce.errand",
        # reserved V5 extension point — opaque full-name, no transformer
        "artemis.bash.command_classification_chain",
    ]
    for name in passive:
        reg.register(name, hold_eligible=False)
    for name in hold_eligible:
        reg.register(name, hold_eligible=True)
    _log.info(
        "event_router: type_registry built (%d passive, %d hold_eligible)"
        " — canonical V3 event names",
        len(passive),
        len(hold_eligible),
    )
    return reg


# ── Subscription + transformer entries ───────────────────────────────────────


@dataclass
class SubscriptionEntry:
    plugin_id: str
    topic: str         # exact name or fnmatch pattern
    mode: EventMode
    weight: int = 0
    sort_name: str = ""


@dataclass
class _TransformerEntry:
    callback: TransformerCallback
    fail_mode: FailMode
    timeout_seconds: float
    timeout_override: float | None  # tracked if set at install


# ── Sort-name ordering (Linux .d convention) ──────────────────────────────────


def _sort_name_key(sort_name: str) -> tuple[int, str]:
    """Sort key so that numeric-prefixed names run LAST (most authoritative).
    Numbers outrank letters; higher number outranks lower.
    e.g. sort order: aa- → 88- → 99- (99 is authoritative, runs last)."""
    if sort_name and sort_name[0].isdigit():
        return (1, sort_name)
    return (0, sort_name)


def _transformer_sort_key(entry: SubscriptionEntry) -> tuple[int, int, str]:
    """Primary: weight asc. Secondary: sort_name_key asc. Last = authoritative."""
    tier, name = _sort_name_key(entry.sort_name)
    return (entry.weight, tier, name)


# ── Pattern matching ──────────────────────────────────────────────────────────


def _topic_matches(pattern: str, event_name: str) -> bool:
    """True if pattern matches event_name. * matches any chars incl. dots."""
    if pattern == event_name:
        return True
    return fnmatch.fnmatch(event_name, pattern)


# ── V2 compat helper ─────────────────────────────────────────────────────────


def _make_compat_listener(plugin_id: str, plugin_cb: PluginEventCallback) -> ListenerCallback:
    """Wrap a V2 plugin-level callback as a ListenerCallback.

    Adapts (plugin_id, event_topic, event_data) → EventContext so the EventRouter
    fan-out can invoke V2 callers that registered via register_plugin_callback."""
    async def _wrapper(ctx: EventContext) -> None:
        await plugin_cb(plugin_id, ctx.event_name, dict(ctx.body))
    return _wrapper


# ── EventRouter ───────────────────────────────────────────────────────────────


class EventRouter:
    """Two-phase event-bus router. Implements EventBus Protocol surface.

    Usage:
      router = EventRouter(type_registry=build_default_type_registry())
      router.register_transformer_callback("my-plugin", "workforce.crew", cb, weight=10)
      router.register_listener_callback("my-plugin", "workforce.crew.succeeded", cb)
      await router.broadcast("workforce.crew", {"crew_name": "alpha"})

    Control-plane integration: inject as event_bus; handler calls subscribe_full()
    for full mode/weight/sort_name; falls back to subscribe() for legacy callers."""

    def __init__(
        self,
        *,
        type_registry: EventTypeRegistry | None = None,
        per_bus_timeout_seconds: float = 30.0,
        emitter: str = "argus",
    ) -> None:
        self._type_registry = type_registry or build_default_type_registry()
        self._per_bus_timeout = per_bus_timeout_seconds
        self._default_emitter = emitter
        # subscription metadata: (plugin_id, topic, mode) → SubscriptionEntry
        self._subs: dict[tuple[str, str, EventMode], SubscriptionEntry] = {}
        # transformer callbacks: (plugin_id, topic) → _TransformerEntry
        self._transformer_entries: dict[tuple[str, str], _TransformerEntry] = {}
        # listener callbacks: (plugin_id, topic) → ListenerCallback
        self._listener_entries: dict[tuple[str, str], ListenerCallback] = {}
        # per-plugin stats
        self._stats: dict[str, PluginStatsEntry] = {}
        # reentry counters: trace_id → {plugin_id: count}
        self._reentry: dict[str, dict[str, int]] = {}
        # V2 compat: plugin-level callbacks (register_plugin_callback model)
        self._plugin_callbacks: dict[str, PluginEventCallback] = {}

    # ── EventBus Protocol surface ─────────────────────────────────────────────

    def subscribe(self, plugin_id: str, event_topic: str) -> None:
        """Legacy subscribe; defaults to LISTENER mode."""
        self.subscribe_full(plugin_id, event_topic, EventMode.LISTENER)

    def subscribe_full(
        self,
        plugin_id: str,
        event_topic: str,
        mode: EventMode,
        weight: int = 0,
        sort_name: str = "",
    ) -> None:
        """Full subscription with mode/weight/sort_name. Idempotent on key."""
        key = (plugin_id, event_topic, mode)
        self._subs[key] = SubscriptionEntry(
            plugin_id=plugin_id,
            topic=event_topic,
            mode=mode,
            weight=weight,
            sort_name=sort_name,
        )
        _log.info(
            "event_router: %r subscribed to %r mode=%s weight=%d sort_name=%r",
            plugin_id, event_topic, mode.value, weight, sort_name,
        )

    def unsubscribe(self, plugin_id: str, event_topic: str | None = None) -> None:
        """Remove subscriptions. event_topic=None removes ALL for plugin_id."""
        to_remove = [
            k for k in self._subs
            if k[0] == plugin_id and (event_topic is None or k[1] == event_topic)
        ]
        for k in to_remove:
            del self._subs[k]
        _log.info(
            "event_router: %r unsubscribed from %s",
            plugin_id, repr(event_topic) if event_topic else "ALL",
        )

    async def broadcast(self, event_topic: str, event_data: dict[str, Any]) -> None:
        """Route an event through the router. Creates a fresh trace-ID.
        Cleans up reentry counters after the entire causal chain settles."""
        trace_id = str(uuid.uuid4())
        try:
            await self._dispatch(trace_id, event_topic, event_data, self._default_emitter)
        finally:
            self._cleanup_reentry(trace_id)

    # ── Callback registration (for testing + supervisor wiring) ───────────────

    def register_transformer_callback(
        self,
        plugin_id: str,
        topic: str,
        callback: TransformerCallback,
        *,
        weight: int = 0,
        sort_name: str = "",
        fail_mode: FailMode = FailMode.OPEN,
        timeout_seconds: float = 5.0,
        timeout_override: float | None = None,
    ) -> None:
        """Register a direct Transformer callback. subscribe_full() with
        mode=TRANSFORMER is called automatically."""
        self.subscribe_full(plugin_id, topic, EventMode.TRANSFORMER, weight, sort_name)
        entry = _TransformerEntry(
            callback=callback,
            fail_mode=fail_mode,
            timeout_seconds=timeout_seconds,
            timeout_override=timeout_override,
        )
        self._transformer_entries[(plugin_id, topic)] = entry
        if timeout_override is not None:
            _log.warning(
                "event_router: transformer %r/%r has timeout override %.1fs"
                " (default was %.1fs) — tracked for observability",
                plugin_id, topic, timeout_override, timeout_seconds,
            )

    def register_listener_callback(
        self,
        plugin_id: str,
        topic: str,
        callback: ListenerCallback,
    ) -> None:
        """Register a direct Listener callback. subscribe_full() is called automatically."""
        self.subscribe_full(plugin_id, topic, EventMode.LISTENER)
        self._listener_entries[(plugin_id, topic)] = callback

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_plugin_stats(self, plugin_id: str) -> PluginStatsEntry | None:
        return self._stats.get(plugin_id)

    def all_plugin_stats(self) -> dict[str, PluginStatsEntry]:
        return dict(self._stats)

    # ── V2 compat: plugin-level callback registration ────────────────────────

    def register_plugin_callback(
        self, plugin_id: str, callback: PluginEventCallback
    ) -> None:
        """V2 compat shim replicating EventBusImpl.register_plugin_callback.

        Stores a plugin-level callback invoked for every topic the plugin has
        subscribed to via subscribe(). Idempotent — replaces any existing entry.
        Callback signature: (plugin_id, event_topic, event_data) -> Awaitable[None].

        Works whether called before or after subscribe(): _get_listeners resolves
        the compat wrapper at broadcast time against current subscriptions."""
        self._plugin_callbacks[plugin_id] = callback
        _log.info("event_router: registered plugin callback for %r", plugin_id)

    def unregister_plugin_callback(self, plugin_id: str) -> None:
        """V2 compat shim replicating EventBusImpl.unregister_plugin_callback.

        Removes the plugin-level callback. Idempotent on missing plugin_id.
        Does NOT remove subscriptions — caller should also call unsubscribe()."""
        self._plugin_callbacks.pop(plugin_id, None)
        _log.info("event_router: unregistered plugin callback for %r", plugin_id)

    # ── Internal: subscription lookups ───────────────────────────────────────

    def _get_matching_subs(
        self, event_topic: str, mode: EventMode
    ) -> list[SubscriptionEntry]:
        return [
            s for s in self._subs.values()
            if s.mode == mode and _topic_matches(s.topic, event_topic)
        ]

    def _get_transformers_ordered(
        self, event_topic: str
    ) -> list[tuple[SubscriptionEntry, _TransformerEntry]]:
        """Return Transformers sorted ascending (lower first); last = authoritative."""
        subs = self._get_matching_subs(event_topic, EventMode.TRANSFORMER)
        result: list[tuple[SubscriptionEntry, _TransformerEntry]] = []
        for sub in sorted(subs, key=_transformer_sort_key):
            entry = self._transformer_entries.get((sub.plugin_id, sub.topic))
            if entry is not None:
                result.append((sub, entry))
        return result

    def _get_listeners(self, event_topic: str) -> list[tuple[str, ListenerCallback]]:
        subs = self._get_matching_subs(event_topic, EventMode.LISTENER)
        result: list[tuple[str, ListenerCallback]] = []
        for sub in subs:
            cb: ListenerCallback | None = self._listener_entries.get((sub.plugin_id, sub.topic))
            if cb is None:
                # V2 compat: no direct listener entry → check plugin-level callback
                plugin_cb = self._plugin_callbacks.get(sub.plugin_id)
                if plugin_cb is not None:
                    cb = _make_compat_listener(sub.plugin_id, plugin_cb)
            if cb is not None:
                result.append((sub.plugin_id, cb))
        return result

    # ── Internal: stats update ────────────────────────────────────────────────

    def _update_stats(self, plugin_id: str, duration_ms: float, *, flagged: bool = False) -> None:
        if plugin_id not in self._stats:
            self._stats[plugin_id] = PluginStatsEntry(plugin_id=plugin_id)
        s = self._stats[plugin_id]
        s.total_invocations += 1
        s.total_duration_ms += duration_ms
        s.last_duration_ms = duration_ms
        if duration_ms > s.max_duration_ms:
            s.max_duration_ms = duration_ms
        if flagged:
            s.flagged = True

    # ── Internal: reentry breaker ─────────────────────────────────────────────

    def _check_and_bump_reentry(self, trace_id: str, plugin_id: str) -> bool:
        """Increment reentry count for plugin in this chain. Returns True if
        count now EXCEEDS the limit (i.e., this invocation should be rejected)."""
        chain = self._reentry.setdefault(trace_id, {})
        chain[plugin_id] = chain.get(plugin_id, 0) + 1
        return chain[plugin_id] > _REENTRY_LIMIT

    def _cleanup_reentry(self, trace_id: str) -> None:
        self._reentry.pop(trace_id, None)

    # ── Internal: fan-out to Listeners ────────────────────────────────────────

    async def _fan_out_listeners(
        self, event_topic: str, envelope: EventEnvelope
    ) -> None:
        """Concurrent fan-out to Listeners. Exception isolation: slow/bad listeners
        never stall siblings (matches EventBusImpl.broadcast() invariant)."""
        listeners = self._get_listeners(event_topic)
        if not listeners:
            return

        ctx = EventContext(
            trace_id=envelope.trace_id,
            event_name=envelope.event_name,
            emitter=envelope.emitter,
            timestamp=envelope.timestamp,
            body=MappingProxyType(envelope.body),  # type: ignore[arg-type]
        )

        async def _call(plugin_id: str, cb: ListenerCallback) -> None:
            start = time.monotonic()
            try:
                await cb(ctx)
            finally:
                self._update_stats(plugin_id, (time.monotonic() - start) * 1000)

        results = await asyncio.gather(
            *[_call(pid, cb) for pid, cb in listeners],
            return_exceptions=True,
        )
        for (plugin_id, _), result in zip(listeners, results):
            if isinstance(result, Exception):
                _log.warning(
                    "event_router: listener %r raised for topic %r: %s",
                    plugin_id, event_topic, result,
                )

    # ── Internal: Transformer invocation ─────────────────────────────────────

    async def _invoke_transformer(
        self,
        sub: SubscriptionEntry,
        entry: _TransformerEntry,
        ctx: EventContext,
        builder: InstructionBuilder,
    ) -> TransformerReturn:
        """Invoke one Transformer with timeout + fail-mode enforcement."""
        timeout = min(entry.timeout_seconds, self._per_bus_timeout)
        start = time.monotonic()
        try:
            result = await asyncio.wait_for(
                entry.callback(ctx, builder), timeout=timeout
            )
            duration_ms = (time.monotonic() - start) * 1000
            self._update_stats(sub.plugin_id, duration_ms)
            return result
        except (asyncio.TimeoutError, Exception) as exc:
            duration_ms = (time.monotonic() - start) * 1000
            is_timeout = isinstance(exc, asyncio.TimeoutError)
            reason = f"timeout after {timeout}s" if is_timeout else str(exc)
            _log.error(
                "event_router: ALERT transformer %r for topic %r %s — fail_mode=%s"
                " — plugin flagged",
                sub.plugin_id, sub.topic, reason, entry.fail_mode.value,
            )
            self._update_stats(sub.plugin_id, duration_ms, flagged=True)
            if entry.fail_mode == FailMode.CLOSED:
                return ExitClosed(reason=f"transformer_crash: {reason}")
            return ExitOpen()  # fail-open: skip this transformer's mods

    # ── Internal: instruction validation ─────────────────────────────────────

    def _validate_instruction(self, instr: TransformerInstruction) -> None:
        """Raise RejectError for reserved V4 instruction types."""
        if instr.type in _RESERVED_TYPES:
            raise RejectError(
                reason="reserved_instruction_type",
                human_message=(
                    f"Instruction type '{instr.type.value}' is reserved for V4 and"
                    " raises RejectError in V3."
                ),
                correction_hint="Use modify_action or reject in V3.",
            )

    # ── Internal: main dispatch ───────────────────────────────────────────────

    async def _dispatch(
        self,
        trace_id: str,
        event_topic: str,
        event_data: dict[str, Any],
        emitter: str,
    ) -> None:
        hold_eligible = self._type_registry.is_hold_eligible(event_topic)
        transformers = self._get_transformers_ordered(event_topic) if hold_eligible else []

        envelope = EventEnvelope(
            trace_id=trace_id,
            timestamp=time.time(),
            emitter=emitter,
            event_name=event_topic,
            body=dict(event_data),
        )

        if not hold_eligible or not transformers:
            # Passive path: single broadcast to all Listeners
            await self._fan_out_listeners(event_topic, envelope)
            return

        # Two-phase path ──────────────────────────────────────────────────────

        # Phase 1: fire .requested to inform observers of the attempt
        requested_env = EventEnvelope(
            trace_id=trace_id,
            timestamp=envelope.timestamp,
            emitter=emitter,
            event_name=f"{event_topic}.requested",
            body=dict(event_data),
        )
        await self._fan_out_listeners(f"{event_topic}.requested", requested_env)

        # Invoke Transformers sequentially; each sees prior-applied mods
        current_body = dict(event_data)
        instructions_run: list[dict[str, Any]] = []
        per_outcome: dict[str, Any] = {}
        action_committed = False
        aborted_reason: str | None = None

        builder = InstructionBuilder()

        for sub, t_entry in transformers:
            breaker_tripped = self._check_and_bump_reentry(trace_id, sub.plugin_id)

            ctx = EventContext(
                trace_id=trace_id,
                event_name=event_topic,
                emitter=emitter,
                timestamp=envelope.timestamp,
                body=MappingProxyType(current_body),  # type: ignore[arg-type]
            )

            ret = await self._invoke_transformer(sub, t_entry, ctx, builder)

            if breaker_tripped:
                # Reentry limit exceeded: reject this plugin's return and emit breaker event
                _log.error(
                    "event_router: BREAKER TRIPPED — plugin %r re-entered chain %r"
                    " more than %d times; return-instruction rejected",
                    sub.plugin_id, trace_id, _REENTRY_LIMIT,
                )
                await self._dispatch(
                    trace_id,
                    _BREAKER_TRIPPED,
                    {"plugin_id": sub.plugin_id, "trace_id": trace_id},
                    emitter="argus",
                )
                instructions_run.append({
                    "plugin_id": sub.plugin_id, "type": "breaker_rejected",
                    "weight": sub.weight, "sort_name": sub.sort_name,
                })
                per_outcome[sub.plugin_id] = {"status": "breaker_rejected"}
                continue  # skip this plugin's instruction

            if isinstance(ret, ExitClosed):
                aborted_reason = ret.reason
                instructions_run.append({
                    "plugin_id": sub.plugin_id, "type": "reject",
                    "weight": sub.weight, "sort_name": sub.sort_name,
                    "reason": ret.reason,
                })
                per_outcome[sub.plugin_id] = {"status": "rejected", "reason": ret.reason}
                break

            if isinstance(ret, OperatingInstruction):
                try:
                    self._validate_instruction(ret.instruction)
                except RejectError:
                    raise  # let RejectError surface to caller

                if ret.instruction.type == InstructionType.MODIFY_ACTION:
                    current_body = dict(ret.instruction.payload)
                    instructions_run.append({
                        "plugin_id": sub.plugin_id, "type": "modify_action",
                        "weight": sub.weight, "sort_name": sub.sort_name,
                    })
                    per_outcome[sub.plugin_id] = {"status": "applied"}
            else:
                # ExitOpen (skip)
                instructions_run.append({
                    "plugin_id": sub.plugin_id, "type": "skip",
                    "weight": sub.weight, "sort_name": sub.sort_name,
                })
                per_outcome[sub.plugin_id] = {"status": "skipped"}

        if aborted_reason is not None:
            # Fire .rejected to Listeners
            rejected_env = EventEnvelope(
                trace_id=trace_id,
                timestamp=time.time(),
                emitter=emitter,
                event_name=f"{event_topic}.rejected",
                body={"original_body": event_data, "reason": aborted_reason},
            )
            await self._fan_out_listeners(f"{event_topic}.rejected", rejected_env)
            return

        # Phase 2: action committed — fire .succeeded with enriched payload
        action_committed = True
        executed_payload = EventExecutedPayload(
            action_committed=action_committed,
            instructions_run=instructions_run,
            per_instruction_outcome=per_outcome,
            aborted_reason=aborted_reason,
        )
        succeeded_env = EventEnvelope(
            trace_id=trace_id,
            timestamp=time.time(),
            emitter=emitter,
            event_name=f"{event_topic}.succeeded",
            body={
                "committed_body": current_body,
                "executed": {
                    "action_committed": executed_payload.action_committed,
                    "instructions_run": executed_payload.instructions_run,
                    "per_instruction_outcome": executed_payload.per_instruction_outcome,
                    "aborted_reason": executed_payload.aborted_reason,
                },
            },
        )
        await self._fan_out_listeners(f"{event_topic}.succeeded", succeeded_env)


# ── Factory ────────────────────────────────────────────────────────────────────


def create_event_router(
    *,
    per_bus_timeout_seconds: float = 30.0,
    emitter: str = "argus",
) -> EventRouter:
    """Construct an EventRouter with a pre-populated default event-type registry."""
    return EventRouter(
        type_registry=build_default_type_registry(),
        per_bus_timeout_seconds=per_bus_timeout_seconds,
        emitter=emitter,
    )
