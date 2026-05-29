"""Hermes admin-socket consumer client for Argus Phase G (path γ).

Connects to Hermes's admin REP socket at ipc:///run/orchestrator/admin.ipc
and polls the existing `audit-query` and `agent-list` admin RPCs at a
1-5s cadence. Translates inbound audit records (MESSAGE_SENT / READ /
AGENT_REGISTERED / UNREGISTERED) into typed events delivered through a
registered callback to G3 (event_rebroadcast).

Polling strategy (sealed; matches Hermes v1 admin-socket API as of
2026-05-18, orchestrator/daemon/wiring.py:2237):
  1. Each tick: poll `agent-list` → enumerate active agents.
  2. For each active agent: poll `audit-query {agent_id, limit=200,
     event_type=None}` — request all 4 event types in one call (avoids
     4x request multiplier per agent; we filter client-side).
  3. Dedupe records by trace_id via a bounded set (CAP =
     DEDUPE_TRACE_CAP). Records with trace_id already-seen are dropped
     silently.
  4. Filter records by timestamp > last_seen_timestamp[agent_id]; advance
     the per-agent cursor after processing.
  5. Filter event_type to the 4 sealed types (drop any other audit event
     types Hermes might emit — e.g., wake events — Argus does not consume
     those in v1).
  6. For each NEW + filtered record: invoke registered callback with
     event_kind `"audit:<EVENT_TYPE>"` and payload dict.

Reconnect-with-backoff (sealed per plan §G mandatory):
  - Initial backoff 1s; doubles on each successive failure (1 → 2 → 4 →
    8 → 16 → 30) cap 30s; NEVER gives up (no max-retry exit).
  - On socket error OR receive-timeout (5s): close socket, sleep backoff,
    re-open, retry. Emit `admin_socket:disconnected` on FIRST detected
    failure of an established connection; emit `admin_socket:reconnected`
    when the next successful poll completes after a disconnect.
  - On reconnect, Argus does NOT replay missed events — the next periodic
    reconciliation (G4) detects drift via snapshot diff. This is the
    sealed missed-events-on-reconnect risk acknowledged in plan §G
    known-risks.

Hermes-side dependency status (sealed at brief authoring time):
  - `audit-query` live-stream: NO Hermes-side change needed. Works as-is.
  - `agent-queue` extended snapshot fields (`unread`, `last_sent_at`,
    `last_read_at`): TL-Daemon PR in flight at PM-Hermes side; ETA
    2-3hr from 2026-05-18 ~12:00Z. NOT this worker's consumption surface
    — G4 reconciliation consumes that. G1 only consumes `audit-query` +
    `agent-list`.

Sealed invariants (do NOT relax):
  - One ZMQ REQ socket per client instance; one asyncio task per client.
    NO multi-threading; cooperative async only.
  - REQ pattern: every send_json MUST be paired with recv_json BEFORE
    the next send_json on the same socket. The poller is strictly
    serial — `agent-list`, then per-agent `audit-query`, no concurrency
    on the same socket.
  - Receive timeout = 5s. Beyond that, treat as disconnect; close socket
    + backoff + reopen.
  - Callbacks are invoked via `await callback(event_kind, event_data)`
    — async signature; per-callback exception is logged WARN + dropped
    (cooperative fan-out failure does NOT stall the poll loop).
  - Dedupe set is bounded at DEDUPE_TRACE_CAP. On overflow, oldest
    entries are dropped (insertion-order via dict-based FIFO).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

import zmq
import zmq.asyncio

from artemis._interfaces import AdminSocketClient, InboxStateRecord  # noqa: F401

_log = logging.getLogger(__name__)


# ============================================================================
# Constants — sealed per design above
# ============================================================================


ADMIN_ENDPOINT: str = "ipc:///run/orchestrator/admin.ipc"
"""ZMQ endpoint of Hermes orchestrator-daemon admin REP socket. Path is
literal per orchestrator/daemon/server.py:24 (ADMIN_IPC constant). DO NOT
parameterize unless TL coordinates with PM-Argus first."""

POLL_INTERVAL_S: float = 2.0
"""Default poll interval. 2s gives ~30 ticks/min × N active agents per
tick (~10s of agents in active orchestration during this build). At 1s
cadence ~60 ticks/min × 10 agents = 600 RPCs/min; sustainable on local
IPC but reserved for spike-volume periods. Configurable via constructor
to enable G4 reconciliation to also poll on a separate cadence."""

RECV_TIMEOUT_MS: int = 5000
"""Per-RPC receive timeout. If a single recv_json exceeds 5s, treat the
socket as disconnected and enter backoff. ZMQ REQ pattern requires socket
recreation after timeout (REQ state machine is one-shot per recv)."""

BACKOFF_INITIAL_S: float = 1.0
BACKOFF_CAP_S: float = 30.0
"""Reconnect-with-backoff: 1s → 2s → 4s → 8s → 16s → 30s (cap). NEVER
gives up — no max-retry exit. Per plan §G mandatory invariant."""

DEDUPE_TRACE_CAP: int = 10000
"""Client-side dedupe set cap. trace_ids are unique per audit record;
keep last 10000 seen across all agents to handle out-of-order delivery
and re-poll dupes (Hermes audit-query has no since_timestamp cursor;
we rely on client-side dedupe). Estimated steady-state volume <100/sec
across all agents → 10000 covers ~100s of audit history; large enough
to absorb reconnect-and-rescan windows without false-positive
re-processing of stale records."""

AUDIT_EVENT_TYPES_OF_INTEREST: frozenset[str] = frozenset({
    "MESSAGE_SENT",
    "MESSAGE_READ",
    "AGENT_REGISTERED",
    "AGENT_UNREGISTERED",
})
"""The 4 audit EventType values Argus consumes. Other audit records
(wake, error, hierarchy mutations) are filtered client-side. If Hermes
extends EventType, Argus's filter set must be widened in lockstep —
sealed v1 surface."""

AUDIT_QUERY_LIMIT: int = 200
"""Per-RPC limit on audit-query response. Hermes's handler caps at 200
(orchestrator/daemon/wiring.py:2242 — `min(int(request.get('limit', 50)),
200)`). At 200 records/tick × 2s cadence per active agent, sustains
100 audit events/sec/agent without dropping — well above observed
Argus-build steady state (<10/sec across all agents).

KNOWN LIMIT: if a single agent emits >200 audit events in 2s (i.e.,
>100/sec), the oldest get dropped from this poll. Acceptable v1 risk
(no observed approach to this volume). Mitigated by G4 reconciliation
(60s drift detection)."""

_SNAPSHOT_MSG_CAP: int = 100
"""Local cap for recent_msg_ids in pull_inbox_snapshot. Mirrors
inbox_state.RECENT_MSG_IDS_CAP; kept local to avoid cross-module import
at the live-stream surface (G1 only reads agent-queue for G4 support)."""


# ============================================================================
# Callback type — single signature for all client-emitted events
# ============================================================================


EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]
"""Single async callback signature for client-emitted events. Receives
(event_kind, event_data):

  event_kind:
    - "audit:MESSAGE_SENT"
    - "audit:MESSAGE_READ"
    - "audit:AGENT_REGISTERED"
    - "audit:AGENT_UNREGISTERED"
    - "admin_socket:disconnected"
    - "admin_socket:reconnected"

  event_data:
    - For "audit:*" kinds: dict matching the Hermes audit response per-
      record shape: {event_type, agent_id, trace_id, timestamp (Unix
      epoch seconds float — translated from ISO-8601 by the client
      BEFORE callback invocation), payload (Hermes audit payload dict)}.
    - For "admin_socket:disconnected": dict {at: float (Unix epoch
      seconds), reason: str — short human description, e.g., 'recv
      timeout', 'zmq EAGAIN', 'connection refused'}.
    - For "admin_socket:reconnected": dict {at: float, downtime_s:
      float — seconds between disconnect and reconnect}.

The G3 event_rebroadcast module registers a single callback that
dispatches by event_kind prefix. Per-callback exceptions during fan-out
are logged WARN by the client and dropped; subsequent ticks continue.
"""


# ============================================================================
# AdminSocketClientImpl — concrete client (implements AdminSocketClient Protocol)
# ============================================================================


class AdminSocketClientImpl:
    """Concrete Hermes admin-socket consumer client. Implements
    artemis._interfaces.AdminSocketClient structurally.

    Single instance per daemon process; owns ONE zmq.asyncio.Context +
    ONE REQ socket + ONE asyncio polling task.

    Lifecycle:
      - Construct via factory `create_admin_socket_client(...)`.
      - Call `start()` from daemon lifespan startup (after asyncio loop
        is running).
      - Call `register_callback(callback)` before or after start; calling
        before start ensures no event is missed.
      - Call `stop()` from daemon lifespan shutdown.
    """

    def __init__(
        self,
        *,
        endpoint: str = ADMIN_ENDPOINT,
        poll_interval_s: float = POLL_INTERVAL_S,
    ) -> None:
        self._endpoint = endpoint
        self._poll_interval_s = poll_interval_s

        self._zmq_ctx: zmq.asyncio.Context | None = None
        self._socket: zmq.asyncio.Socket | None = None
        self._task: asyncio.Task[None] | None = None
        self._stopping: bool = False

        # State carried across reconnects:
        self._callbacks: list[EventCallback] = []
        self._seen_trace_ids: OrderedDict[str, None] = OrderedDict()
        self._last_seen_timestamp: dict[str, float] = {}  # agent_id → ts
        self._connected: bool = False
        self._last_disconnect_at: float | None = None

        # Serializes REQ send/recv pairs between the poll loop and G4
        # pull_inbox_snapshot callers (both share the single REQ socket).
        self._socket_lock: asyncio.Lock = asyncio.Lock()

    # === AdminSocketClient Protocol implementation ===

    def register_callback(self, callback: EventCallback) -> None:
        """Register an event callback. Idempotent on the same object
        reference (no duplicate registration). Multiple callbacks
        receive fan-out (G3 typically registers exactly one; G4 may
        register another for reconciliation-side signaling)."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def unregister_callback(self, callback: EventCallback) -> None:
        """Remove a previously-registered callback. Idempotent on
        missing callback."""
        try:
            self._callbacks.remove(callback)
        except ValueError:
            pass

    async def start(self) -> None:
        """Start the polling loop. Creates the zmq context + socket;
        connects to the admin endpoint; spawns the asyncio polling task.

        If start() is called while a task is already running, the call
        is a no-op (idempotent). Logs WARN if endpoint connection fails
        initially — the polling loop will still start and enter backoff
        (per never-give-up invariant)."""
        if self._task is not None and not self._task.done():
            _log.warning("admin-socket: start() called while already running — no-op")
            return
        self._stopping = False
        self._zmq_ctx = zmq.asyncio.Context()
        try:
            self._socket = self._create_socket()
            _log.info("admin-socket: connected to %s", self._endpoint)
        except zmq.ZMQError as exc:
            _log.warning(
                "admin-socket: initial connect to %s failed (%s); "
                "backoff loop will retry",
                self._endpoint,
                exc,
            )
            self._socket = None
        self._task = asyncio.create_task(
            self._poll_loop(),
            name="admin-socket-poll",
        )

    async def stop(self) -> None:
        """Stop the polling loop. Sets self._stopping=True; cancels the
        task; closes the socket (linger=0); destroys the context. Safe
        to call multiple times. Awaits task cancellation cleanly."""
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._socket is not None:
            self._socket.close(linger=0)
            self._socket = None
        if self._zmq_ctx is not None:
            self._zmq_ctx.destroy(linger=0)
            self._zmq_ctx = None

    def is_healthy(self) -> bool:
        """Implements AdminSocketClient.is_healthy() Protocol method."""
        return self._connected

    async def pull_inbox_snapshot(
        self,
        agent_id: str,
    ) -> "InboxStateRecord":
        """Pull a D19-shape inbox snapshot for agent_id via Hermes's
        `agent-queue` admin RPC. Used by G4 reconciliation on the 60s
        tick to compare against G2's aggregated state.

        Hermes-side dependency status (PM-Hermes PR ETA 2-3hr from
        2026-05-18 ~12:00Z): the agent-queue response will be extended
        with 3 fields (`unread`, `last_sent_at`, `last_read_at`). Until
        the PR lands, this method STUBS those 3 fields:

          unread        → 0 (sentinel — drift detection disabled in
                            unread axis until extension lands)
          last_sent_at  → None
          last_read_at  → None

        # TODO: replace stub with extended agent-queue fields when
        # Hermes-side PR lands (ETA 2-3hr from 2026-05-18 ~12:00Z;
        # PM-Argus will signal via tl-hermes-integration relay). Refactor
        # = small chore commit; remove sentinel defaults; consume
        # response["unread"], response["last_sent_at"],
        # response["last_read_at"] directly.

        `recent_msg_ids` is populated from the current `agent-queue`
        response's `messages` list (Hermes returns QUEUED + PROCESSING
        msgs with {msg_id, sender, type, state, created_at}). Map to
        msg_id list, FIFO order by created_at ascending. Truncate to
        last RECENT_MSG_IDS_CAP entries (concrete cap defined in
        argus/hermes/inbox_state.py).

        Concurrency: shares the same REQ socket as the poll loop;
        protected by self._socket_lock (asyncio.Lock) to serialize
        send/recv pairs. Wait time on lock acquisition is typically
        sub-1s (poll loop's per-RPC pair completes in <100ms on local
        IPC). On socket disconnect mid-pull, raises ZMQError —
        G4 caller treats as a transient miss and retries next 60s tick.
        """
        response = await self._send_admin({"command": "agent-queue", "agent_id": agent_id})
        if response.get("status") != "ok":
            raise zmq.ZMQError(
                zmq.ENOTSUP,
                f"agent-queue error for {agent_id!r}: {response.get('detail', 'unknown')}",
            )
        messages: list[dict[str, Any]] = response.get("messages", [])
        messages_sorted = sorted(messages, key=lambda m: m.get("created_at", ""))
        recent_msg_ids = [m["msg_id"] for m in messages_sorted][-_SNAPSHOT_MSG_CAP:]
        return InboxStateRecord(
            unread=response.get("unread", 0),          # TODO post-extension
            last_sent_at=response.get("last_sent_at"),  # TODO post-extension
            last_read_at=response.get("last_read_at"),  # TODO post-extension
            recent_msg_ids=recent_msg_ids,
        )

    async def dry_run_launch(
        self,
        agent_id: str,
        role: str,
        parent_id: str = "ceo-1",
        workdir: str | None = None,
    ) -> dict[str, Any]:
        """Invoke the dry_run_launch admin RPC and return the raw response dict.

        Wire-format: command="dry_run_launch" (SNAKE_CASE per hermes 6d7d276
        wiring.py:2633). NOT kebab — that is the deferred CLI subcommand.

        Returns raw response dict (status='ok' or status='error').
        Raises ZMQError / asyncio.TimeoutError on socket failure; caller handles.
        """
        request: dict[str, Any] = {
            "command": "dry_run_launch",
            "agent_id": agent_id,
            "role": role,
            "parent_id": parent_id,
        }
        if workdir is not None:
            request["workdir"] = workdir
        return await self._send_admin(request)

    # === Polling loop + helpers (internal; NOT in Protocol) ===

    def _create_socket(self) -> zmq.asyncio.Socket:
        """Create and connect a new REQ socket. Caller holds no lock."""
        assert self._zmq_ctx is not None
        sock: zmq.asyncio.Socket = self._zmq_ctx.socket(zmq.REQ)
        sock.setsockopt(zmq.LINGER, 0)
        sock.connect(self._endpoint)
        return sock

    async def _poll_loop(self) -> None:
        """Main polling task. Runs until self._stopping. Each tick:
          1. If not connected, attempt connect + backoff on failure.
          2. Poll agent-list → enumerate active agents.
          3. For each active agent: poll audit-query → process records.
          4. Sleep self._poll_interval_s; loop."""
        consecutive_failures = 0
        while not self._stopping:
            try:
                if self._socket is None:
                    self._socket = self._create_socket()
                await self._do_tick()
                if not self._connected:
                    if consecutive_failures > 0:
                        await self._handle_reconnect()
                    else:
                        self._connected = True
                consecutive_failures = 0
            except asyncio.CancelledError:
                raise
            except (zmq.ZMQError, asyncio.TimeoutError, OSError) as exc:
                reason = _exc_to_reason(exc)
                _log.warning("admin-socket disconnect: %s", reason)
                await self._handle_disconnect(reason)
                backoff = min(BACKOFF_INITIAL_S * (2 ** consecutive_failures), BACKOFF_CAP_S)
                consecutive_failures += 1
                _log.info(
                    "admin-socket backoff %.1fs (failure %d)", backoff, consecutive_failures
                )
                await asyncio.sleep(backoff)
                continue
            except Exception as exc:
                _log.error("admin-socket unexpected error: %s", exc, exc_info=True)
                backoff = min(BACKOFF_INITIAL_S * (2 ** consecutive_failures), BACKOFF_CAP_S)
                consecutive_failures += 1
                await asyncio.sleep(backoff)
                continue
            await asyncio.sleep(self._poll_interval_s)

    async def _do_tick(self) -> None:
        """Single poll tick. Sends agent-list + per-agent audit-query;
        invokes callbacks for new events. Raises ZMQError /
        asyncio.TimeoutError on socket failure (caller handles backoff)."""
        agent_list_resp = await self._send_admin({"command": "agent-list"})
        agents: list[dict[str, Any]] = agent_list_resp.get("agents", [])
        for agent in agents:
            if agent.get("status") != "ACTIVE":
                continue
            agent_id: str = agent["agent_id"]
            audit_resp = await self._send_admin({
                "command": "audit-query",
                "agent_id": agent_id,
                "limit": AUDIT_QUERY_LIMIT,
            })
            events: list[dict[str, Any]] = audit_resp.get("events", [])
            for record in events:
                await self._process_audit_record(record)

    async def _send_admin(
        self,
        request: dict[str, Any],
    ) -> dict[str, Any]:
        """Send a JSON admin request and recv the response. Wraps the
        REQ send/recv pair with self._socket.send_json / recv_json. If
        recv exceeds RECV_TIMEOUT_MS, raises asyncio.TimeoutError. On
        ZMQ error, raises ZMQError. Caller handles disconnect / backoff."""
        async with self._socket_lock:
            if self._socket is None:
                raise zmq.ZMQError(zmq.EFSM, "socket not initialized")
            await self._socket.send_json(request)
            raw: Any = await asyncio.wait_for(
                self._socket.recv_json(),
                timeout=RECV_TIMEOUT_MS / 1000.0,
            )
        response: dict[str, Any] = raw  # type: ignore[assignment]
        return response

    async def _process_audit_record(self, record: dict[str, Any]) -> None:
        """Process a single audit record. Dedupes by trace_id; filters
        by event_type ∈ AUDIT_EVENT_TYPES_OF_INTEREST; filters by
        timestamp > last_seen_timestamp[agent_id]; on pass, invokes
        callbacks with event_kind 'audit:<EVENT_TYPE>'. Updates
        dedupe set + per-agent cursor."""
        trace_id: str = record.get("trace_id", "")
        if not trace_id:
            return
        if trace_id in self._seen_trace_ids:
            return

        # Record is new — add to bounded dedupe FIFO regardless of further filters.
        while len(self._seen_trace_ids) >= DEDUPE_TRACE_CAP:
            self._seen_trace_ids.popitem(last=False)
        self._seen_trace_ids[trace_id] = None

        event_type: str = record.get("event_type", "")
        if event_type not in AUDIT_EVENT_TYPES_OF_INTEREST:
            return

        ts_str: str = record.get("timestamp", "")
        if not ts_str:
            return
        try:
            ts = _parse_iso_to_unix(ts_str)
        except (ValueError, OverflowError, OSError):
            _log.warning("admin-socket: unparseable timestamp %r in trace %s", ts_str, trace_id)
            return

        agent_id: str = record.get("agent_id", "")
        last_seen = self._last_seen_timestamp.get(agent_id, 0.0)
        if ts <= last_seen:
            return

        self._last_seen_timestamp[agent_id] = max(last_seen, ts)
        normalized = {**record, "timestamp": ts}
        await self._fanout(f"audit:{event_type}", normalized)

    async def _fanout(
        self,
        event_kind: str,
        event_data: dict[str, Any],
    ) -> None:
        """Invoke all registered callbacks. Per-callback exceptions are
        logged WARN + dropped (do NOT stall the poll loop)."""
        for callback in list(self._callbacks):
            try:
                await callback(event_kind, event_data)
            except Exception as exc:
                _log.warning(
                    "admin-socket: callback %r raised on %s: %s",
                    callback,
                    event_kind,
                    exc,
                    exc_info=True,
                )

    async def _handle_disconnect(self, reason: str) -> None:
        """Called from _poll_loop when a tick raises socket error.
        Closes the socket; logs WARN; emits 'admin_socket:disconnected'
        callback if previously connected (debounces multiple disconnect
        callbacks during the same outage)."""
        if self._socket is not None:
            try:
                self._socket.close(linger=0)
            except Exception:
                pass
            self._socket = None
        if self._connected:
            self._connected = False
            self._last_disconnect_at = time.time()
            await self._fanout(
                "admin_socket:disconnected",
                {"at": self._last_disconnect_at, "reason": reason},
            )
        else:
            _log.debug("admin-socket: repeated disconnect suppressed (reason: %s)", reason)

    async def _handle_reconnect(self) -> None:
        """Called from _poll_loop when the next tick succeeds after a
        disconnect window. Re-opens socket; emits
        'admin_socket:reconnected' callback with downtime."""
        if not self._connected:
            now = time.time()
            downtime_s = now - (self._last_disconnect_at or now)
            self._connected = True
            await self._fanout(
                "admin_socket:reconnected",
                {"at": now, "downtime_s": downtime_s},
            )


# ============================================================================
# ISO timestamp parsing helper
# ============================================================================


def _parse_iso_to_unix(iso_str: str) -> float:
    """Convert an ISO-8601 timestamp string (Hermes audit-query format)
    to a Unix epoch seconds float. Robust to trailing 'Z' suffix.

    Hermes formats via datetime.isoformat() which produces ISO-8601
    without trailing Z (Python's default). The audit table stores UNIX
    seconds (int) but the admin RPC reformats via isoformat. We accept
    both forms here for resilience."""
    try:
        dt = datetime.fromisoformat(iso_str)
    except ValueError:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _exc_to_reason(exc: Exception) -> str:
    """Convert a socket exception to a short human-readable reason string."""
    if isinstance(exc, asyncio.TimeoutError):
        return "recv timeout"
    if isinstance(exc, zmq.ZMQError):
        return f"zmq {exc.strerror}"
    return type(exc).__name__


# ============================================================================
# Factory — create_admin_socket_client
# ============================================================================


def create_admin_socket_client(
    *,
    endpoint: str = ADMIN_ENDPOINT,
    poll_interval_s: float = POLL_INTERVAL_S,
) -> AdminSocketClientImpl:
    """Construct an AdminSocketClientImpl. Daemon lifespan wiring
    (PM-Argus path-a follow-up post-G land) calls this once + calls
    start() to launch the polling task.

    Path-a wiring example (NOT this worker's scope):
        admin_client = create_admin_socket_client()
        rebroadcaster = create_event_rebroadcaster(event_bus=_event_bus,
            inbox_state=_inbox_state)
        admin_client.register_callback(rebroadcaster.on_event)
        await admin_client.start()
        # ... in shutdown:
        await admin_client.stop()
    """
    return AdminSocketClientImpl(
        endpoint=endpoint,
        poll_interval_s=poll_interval_s,
    )
