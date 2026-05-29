"""Periodic reconciliation task for Argus Phase G — Hermes consumer.

Every RECONCILE_INTERVAL_S seconds (default 60), enumerates agents
known to G2's InboxState aggregator, pulls per-agent snapshot from
Hermes via G1's AdminSocketClient.pull_inbox_snapshot, reconciles via
G2's InboxStateAggregator.reconcile, and broadcasts
`hermes_state_drift_detected` on F's EventBus when drift > 0.

Plan §G context: the reconciliation pull is the SAFETY NET against
missed events on G1's admin-socket reconnect (Argus does NOT replay
missed events; the 60s drift window is the only correction path). This
loop is critical for inbox-state correctness over the long tail.

Coupling boundaries:
  - Concrete InboxStateAggregatorImpl (not the InboxState Protocol):
    this module imports the concrete class because it needs
    list_known_agents() which is a concrete-only public method (not
    Protocol). Intra-package coupling within artemis.hermes is acceptable
    per Phase G design.
  - AdminSocketClient Protocol (or concrete; either works): you may
    import the Protocol since pull_inbox_snapshot is on the Protocol
    surface.
  - EventBus Protocol or concrete EventBusImpl: same — Protocol surface
    suffices; broadcast is a Protocol method.

Sealed invariants (do NOT relax):
  - The reconciliation loop NEVER exits on transient errors. ZMQError /
    asyncio.TimeoutError / OSError on snapshot pull are caught,
    logged WARN, and the affected agent is SKIPPED for this tick (NOT
    the whole loop). Reconciliation cadence is preserved.
  - Per-agent snapshot pulls are SEQUENTIAL within a tick (not
    concurrent). Rationale: G1's AdminSocketClient internally serializes
    via _socket_lock anyway; gathering them in asyncio.gather wouldn't
    parallelize the underlying admin RPC sends. Sequential keeps the
    code simple + lock-friendly with G1's poll loop.
  - Drift broadcast event_data shape is sealed at the brief; do NOT
    alter field names or add fields without TL+PM coordination (v2-
    compat invariant — v2 Hermes-as-plugin must be able to emit this
    same shape).
  - reconciliation loop yields cooperatively between snapshots
    (asyncio.sleep(0) micro-yield optional but encouraged after each
    agent's snapshot to prevent monopolizing the event loop on very
    large agent counts; v1 active-agent counts are <50, so likely
    unnecessary — document choice in completion STATUS_REPORT).
  - On stop(): cancel the task cleanly; await with CancelledError
    suppression. Idempotent.
"""

from __future__ import annotations

import asyncio
import logging
import time

from zmq import ZMQError

from artemis._interfaces import AdminSocketClient, EventBus
from artemis.hermes.inbox_state import InboxStateAggregatorImpl

_log = logging.getLogger(__name__)


# ============================================================================
# Constants
# ============================================================================


RECONCILE_INTERVAL_S: float = 60.0
"""Default reconciliation interval. Plan §G sealed value; configurable
via constructor for test fixtures. At 60s, the worst-case missed-events
window is 60s + (poll cadence) ≈ 62s; this is the documented limit on
G's state-aggregation freshness."""

TOPIC_STATE_DRIFT_DETECTED: str = "hermes_state_drift_detected"
"""Argus control-plane topic emitted on per-agent drift detection.
Plan §G sealed topic name; underscore form per operational-event
convention (contrast with `hermes.message_sent` dotted form for
rebroadcasts)."""


# ============================================================================
# ReconciliationTaskImpl — concrete task wrapper
# ============================================================================


class ReconciliationTaskImpl:
    """Periodic reconciliation task. Owns one asyncio.Task; spawns on
    start(); cancels on stop().

    Constructor takes dependency-injected references to:
      - admin_client: G1's AdminSocketClient (for pull_inbox_snapshot)
      - inbox_state: G2's InboxStateAggregatorImpl (for reconcile +
        list_known_agents). Note: concrete class, not Protocol —
        list_known_agents is concrete-only.
      - event_bus: F's EventBus (for hermes_state_drift_detected
        broadcast)
    """

    def __init__(
        self,
        *,
        admin_client: AdminSocketClient,
        inbox_state: InboxStateAggregatorImpl,
        event_bus: EventBus,
        interval_s: float = RECONCILE_INTERVAL_S,
    ) -> None:
        self._admin_client = admin_client
        self._inbox_state = inbox_state
        self._event_bus = event_bus
        self._interval_s = interval_s

        self._task: asyncio.Task[None] | None = None
        self._stopping: bool = False

    async def start(self) -> None:
        """Spawn the reconciliation asyncio task. Idempotent on double-
        start (returns silently if already running)."""
        if self._task is not None and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._run_loop(), name="reconciliation-task")
        _log.info("Reconciliation task started, interval=%ss", self._interval_s)

    async def stop(self) -> None:
        """Cancel the reconciliation task; await cleanly. Idempotent."""
        self._stopping = True
        if self._task is None or self._task.done():
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        _log.info("Reconciliation task stopped")

    async def _run_loop(self) -> None:
        """Main reconciliation loop. Runs until self._stopping. Each
        tick: enumerate known agents, pull snapshot per agent, reconcile,
        emit drift broadcast on drift > 0."""
        while not self._stopping:
            try:
                await self._reconcile_tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log.exception("Reconciliation tick failed: %s", exc)
            # Even on exception, sleep + continue. NEVER exit the loop
            # except on cancellation.
            try:
                await asyncio.sleep(self._interval_s)
            except asyncio.CancelledError:
                raise

    async def _reconcile_tick(self) -> None:
        """Single reconciliation tick. Iterates known agents; per agent:
        pull snapshot + reconcile + emit drift broadcast on drift > 0."""
        agent_ids = self._inbox_state.list_known_agents()
        for agent_id in agent_ids:
            try:
                snapshot = await self._admin_client.pull_inbox_snapshot(agent_id)
            except (ZMQError, asyncio.TimeoutError, OSError) as exc:
                _log.warning(
                    "snapshot pull for %s failed (skipping this tick): %s",
                    agent_id,
                    exc,
                )
                await asyncio.sleep(0)
                continue
            # Capture pre-reconcile state for the drift event payload
            # (reconcile replaces internal state, so we snapshot first).
            local_snapshot = self._inbox_state.get_state(agent_id)
            drift = self._inbox_state.reconcile(agent_id, snapshot)
            if drift > 0:
                await self._event_bus.broadcast(
                    TOPIC_STATE_DRIFT_DETECTED,
                    {
                        "agent_id": agent_id,
                        "at": time.time(),
                        "local_snapshot": local_snapshot,
                        "hermes_snapshot": snapshot,
                        "drift_count": drift,
                    },
                )
            await asyncio.sleep(0)


# ============================================================================
# Factory — create_reconciliation_task
# ============================================================================


def create_reconciliation_task(
    *,
    admin_client: AdminSocketClient,
    inbox_state: InboxStateAggregatorImpl,
    event_bus: EventBus,
    interval_s: float = RECONCILE_INTERVAL_S,
) -> ReconciliationTaskImpl:
    """Construct a ReconciliationTaskImpl. Daemon-startup wiring
    (PM-Argus path-a follow-up post-G land) calls this + start()."""
    return ReconciliationTaskImpl(
        admin_client=admin_client,
        inbox_state=inbox_state,
        event_bus=event_bus,
        interval_s=interval_s,
    )
