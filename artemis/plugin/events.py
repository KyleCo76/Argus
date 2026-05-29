"""Lifecycle event pub/sub bus for Argus Phase F Category B.

Plugins SUBSCRIBE_EVENT for event topics they care about; Argus daemon
emits via `broadcast(event_topic, event_data)`; the bus fans out to all
subscribers concurrently via injected per-plugin send callback (bound by
path-a follow-up wiring to each plugin's ControlPlaneServer.broadcast_event).

Stateless from Argus's perspective: subscriptions are in-memory; on
daemon restart plugins must re-subscribe via SUBSCRIBE_EVENT control-plane
RPC after reconnect. No replay buffer in v1.

Per-subscriber fan-out (sealed): slow subscribers NEVER stall siblings.
broadcast() uses asyncio.gather(return_exceptions=True); per-subscriber
exceptions are logged WARN + dropped; other subscribers unaffected.

Wire-protocol integration: argus/plugin/control_plane.py currently stubs
the SubscribeEventMessage handler (logs + empty success response). The
path-a follow-up wiring commit (PM-Argus's scope) modifies control_plane.py
to inject the EventBusImpl instance + call `event_bus.subscribe(plugin_name,
msg.event_topic)` when SubscribeEventMessage arrives. Until that wiring
lands, this module is a daemon-side-only event source with no plugin-side
subscriptions wired in.

Sealed invariants (do NOT relax without TL + PM coordination):
  - subscribe() is idempotent on (plugin_id, event_topic) — set semantics.
  - unsubscribe(plugin_id, event_topic=None) removes ALL plugin's subs.
  - broadcast() is concurrent fan-out via asyncio.gather; per-subscriber
    drop on exception (no chain-stall).
  - Topic names are NOT enum-validated; arbitrary strings allowed (plugin
    typos surface as silent no-delivery, not hard errors).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from artemis._interfaces import EventBus  # noqa: F401  (Protocol; reference only)

_log = logging.getLogger(__name__)


# ============================================================================
# Callback type — injected at construction; bound by path-a wiring to each
# plugin's ControlPlaneServer.broadcast_event method
# ============================================================================


PluginEventCallback = Callable[[str, str, dict[str, Any]], Awaitable[None]]
"""Per-plugin async event-send callback. Signature: (plugin_id, event_topic,
event_data) -> awaitable None. The path-a follow-up wiring closes a
per-plugin callback over each plugin's ControlPlaneServer.broadcast_event
method, then registers all callbacks with the EventBusImpl via constructor
injection (or dynamically via a register_plugin_callback method — see §4.1.3).

Implementation note: each plugin has its own ControlPlaneServer + UDS socket;
isolating sends per-callback ensures one plugin's socket backpressure does
NOT affect other plugins' sends."""


# ============================================================================
# EventBusImpl — concrete event bus (implements EventBus Protocol)
# ============================================================================


class EventBusImpl:
    """Concrete lifecycle event pub/sub bus. Implements
    artemis._interfaces.EventBus structurally.

    Single instance per daemon process; per-plugin state lives in internal
    dicts/sets.

    Lifecycle integration:
      - On plugin healthy transition (path-a wiring): supervisor calls
        `event_bus.register_plugin_callback(plugin_id, callback)` where
        callback is the per-plugin send closure over ControlPlaneServer.
        broadcast_event for that plugin.
      - On plugin SUBSCRIBE_EVENT message arrival (path-a wiring):
        control_plane.py calls `event_bus.subscribe(plugin_id, event_topic)`.
      - On plugin transition out of healthy: supervisor calls
        `event_bus.unsubscribe(plugin_id)` (no topic = remove all) and
        `event_bus.unregister_plugin_callback(plugin_id)`.

    Daemon-side emission:
      - Argus internal code calls `await event_bus.broadcast(event_topic,
        event_data)`. Bus iterates subscribers for the topic; fans out via
        each plugin's registered callback concurrently.
    """

    def __init__(self) -> None:
        # event_topic → set of plugin_ids subscribed to that topic
        self._subscribers: dict[str, set[str]] = {}
        # plugin_id → async send callback (bound by path-a wiring at
        # plugin-healthy transition); None until registered
        self._plugin_callbacks: dict[str, PluginEventCallback] = {}

    # === EventBus Protocol implementation ===

    def subscribe(self, plugin_id: str, event_topic: str) -> None:
        """Register plugin_id as a subscriber for event_topic. Idempotent —
        set semantics (no duplicates). The plugin must have a registered
        callback via register_plugin_callback() before broadcasts will
        reach it (if no callback, the broadcast skips with DEBUG log)."""
        self._subscribers.setdefault(event_topic, set()).add(plugin_id)
        _log.info(
            "event_bus: plugin %r subscribed to topic %r", plugin_id, event_topic
        )

    def unsubscribe(
        self, plugin_id: str, event_topic: str | None = None
    ) -> None:
        """Remove plugin_id's subscriptions. If event_topic is None, removes
        ALL subscriptions for plugin (typically called on plugin transition
        out of healthy). Idempotent on missing subscriptions."""
        if event_topic is None:
            # Remove plugin from all topic sets
            for topic, subs in list(self._subscribers.items()):
                subs.discard(plugin_id)
                if not subs:
                    # Clean up empty topic sets
                    del self._subscribers[topic]
            _log.info("event_bus: plugin %r unsubscribed from ALL topics", plugin_id)
        else:
            subs = self._subscribers.get(event_topic)
            if subs is not None:
                subs.discard(plugin_id)
                if not subs:
                    del self._subscribers[event_topic]
                _log.info(
                    "event_bus: plugin %r unsubscribed from topic %r",
                    plugin_id,
                    event_topic,
                )

    async def broadcast(
        self, event_topic: str, event_data: dict[str, Any]
    ) -> None:
        """Fan out an event to all current subscribers of event_topic.

        Concurrent dispatch via asyncio.gather(return_exceptions=True);
        per-subscriber backpressure or exception is logged WARN + dropped;
        other subscribers unaffected. Returns after all sends settle (some
        as exception, some as success).

        Subscribers without a registered callback are skipped with DEBUG log
        (subscription without callback indicates a path-a wiring race —
        plugin sent SUBSCRIBE_EVENT before the supervisor's healthy
        transition wired up the callback; the v1 design assumes the
        wiring is sequenced correctly and this race is rare).
        """
        subs = self._subscribers.get(event_topic, set())
        if not subs:
            return

        tasks: list[Awaitable[None]] = []
        dispatched: list[str] = []
        for plugin_id in sorted(subs):
            callback = self._plugin_callbacks.get(plugin_id)
            if callback is None:
                _log.debug(
                    "event_bus: subscriber %r has no registered callback;"
                    " skipping broadcast for topic %r",
                    plugin_id,
                    event_topic,
                )
                continue
            dispatched.append(plugin_id)
            tasks.append(callback(plugin_id, event_topic, event_data))

        if not tasks:
            return

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for plugin_id, result in zip(dispatched, results):
            if isinstance(result, Exception):
                _log.warning(
                    "event_bus: broadcast to %r for topic %r raised: %s",
                    plugin_id,
                    event_topic,
                    result,
                )

    # === Concrete-only callback registration (NOT in F.1 EventBus Protocol) ===
    # Path-a follow-up wiring calls these on plugin healthy/unhealthy
    # transitions. The Protocol doesn't include them because plugin-callback
    # injection is an implementation detail of HOW the bus reaches plugins;
    # the Protocol is the daemon-side caller's surface (subscribe/unsubscribe/
    # broadcast).

    def register_plugin_callback(
        self, plugin_id: str, callback: PluginEventCallback
    ) -> None:
        """Bind a per-plugin async event-send callback. Called by path-a
        wiring on plugin healthy transition. Idempotent — REPLACES any
        existing callback (covers state-machine quirks where the same
        plugin re-enters healthy with a fresh ControlPlaneServer)."""
        self._plugin_callbacks[plugin_id] = callback
        _log.info("event_bus: registered callback for plugin %r", plugin_id)

    def unregister_plugin_callback(self, plugin_id: str) -> None:
        """Remove the per-plugin callback. Called by path-a wiring on
        plugin unhealthy transition. Idempotent on missing plugin_id.
        Does NOT remove subscriptions — caller should also unsubscribe()
        the plugin from all topics for full cleanup."""
        self._plugin_callbacks.pop(plugin_id, None)
        _log.info("event_bus: unregistered callback for plugin %r", plugin_id)

    # === Query helpers (NOT in F.1 EventBus Protocol) ===
    # For introspection + debugging; path-a wiring may use these for
    # health-check / status endpoints.

    def list_subscribers(self, event_topic: str) -> list[str]:
        """Return a sorted list of plugin_ids subscribed to event_topic.
        Empty list if no subscribers."""
        return sorted(self._subscribers.get(event_topic, set()))

    def list_topics_for_plugin(self, plugin_id: str) -> list[str]:
        """Return a sorted list of event_topics plugin_id is subscribed to.
        Empty list if no subscriptions."""
        return sorted(
            topic for topic, subs in self._subscribers.items() if plugin_id in subs
        )


# ============================================================================
# Factory — create_event_bus
# ============================================================================


def create_event_bus() -> EventBusImpl:
    """Construct an EventBusImpl. No constructor args — plugin callbacks
    are registered post-construction via register_plugin_callback() by the
    path-a follow-up wiring on each plugin's healthy transition.

    The daemon's startup (path-a follow-up commit) creates a single
    EventBusImpl instance via this factory and passes it to:
      - The supervisor's lifecycle hooks (for register_plugin_callback /
        unregister_plugin_callback on healthy / unhealthy transitions;
        unsubscribe(plugin_id) for full plugin-out cleanup).
      - The control_plane.py SubscribeEventMessage handler (currently
        stubbed at lines 276-287; path-a wiring rewires to call
        event_bus.subscribe(plugin_id, msg.event_topic) instead).
      - Daemon-internal emitters (e.g., supervisor when emitting
        session_started; state observers when emitting session_stalled).
    """
    return EventBusImpl()
