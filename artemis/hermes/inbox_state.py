"""Per-agent inbox state aggregator for Argus Phase G — Hermes consumer.

Maintains the canonical D19 inbox-state shape per agent_id:
`{unread, last_sent_at, last_read_at, recent_msg_ids}`. State is built up
by consuming Hermes admin-socket events (MESSAGE_SENT, MESSAGE_READ) via
the G3 event_rebroadcast translator, and reconciled against Hermes's
authoritative snapshot every 60s by the G4 reconciliation task.

Consumed by:
  - argus/hermes/event_rebroadcast.py (G3) — calls record_message_sent /
    record_message_read on inbound Hermes admin-socket events.
  - argus/hermes/reconciliation.py (G4) — calls get_state + reconcile()
    on the 60s snapshot tick.
  - argus/daemon/mcp_server.py (path-a follow-up, post-G land) — calls
    get_state(agent_id) from the mcp://sessions/{agent_id}/inbox resource
    handler; permission gate is Phase E STUB (returns True) — see
    `# TODO: Phase E gate stub` markers at the call site (mcp_server.py
    addition is NOT this worker's scope; this module just provides
    get_state).

Sealed invariants (do NOT relax without TL + PM coordination):
  - Pure synchronous methods; NO `async def`. All callers are on the
    single Argus daemon event loop; dict mutations between event-loop
    ticks are cooperatively safe without locks. Do NOT introduce
    asyncio.Lock — it's a footgun that signals false threading.
  - `unread` is floored at 0. A MESSAGE_READ arriving before the
    corresponding MESSAGE_SENT (Argus started mid-stream OR reconciliation
    saw old read-receipts) MUST NOT produce negative unread.
  - `recent_msg_ids` is FIFO-capped at RECENT_MSG_IDS_CAP (= 100). When
    cap is exceeded on append, oldest entry is evicted. This is the only
    bounded resource in the aggregator; unread/last_*_at are O(1) per agent.
  - Per-agent state is created lazily on first reference (record_* call
    OR get_state call). get_state for an unknown agent returns a fresh
    zero-state record (NOT None) — simplifies caller code.
  - reconcile() is authoritative: when given a Hermes snapshot for an
    agent, it REPLACES the aggregator's state for that agent and returns
    the drift count (0 if no drift; >0 if any field differed). The
    aggregator never tells Hermes it's wrong — Hermes is canonical.
  - No persistence. Daemon restart loses all state; the 60s reconciliation
    pull rebuilds from Hermes.
"""

from __future__ import annotations

import logging
from collections import deque
from typing import TypedDict

from artemis._interfaces import InboxState  # noqa: F401  (Protocol; reference only)

_log = logging.getLogger(__name__)


# ============================================================================
# Constants
# ============================================================================


RECENT_MSG_IDS_CAP: int = 100
"""Per-agent FIFO cap on recent_msg_ids list. The MCP resource consumer
needs only the recent tail; bounded cap keeps the aggregator memory-stable
under high message volume. Cap value matches the operational scale
observed during Phase B/C/F bring-up (~10s of msgs/min per active agent
in the multi-TL parallel-build window)."""


# ============================================================================
# InboxStateRecord — D19 shape returned by get_state
# ============================================================================


class InboxStateRecord(TypedDict):
    """The D19-sealed inbox-state shape returned to MCP-resource callers.

    All timestamps are Unix epoch seconds (float). The TypedDict is plain
    JSON-serializable for direct return from the MCP resource handler
    without re-shaping.
    """

    unread: int
    last_sent_at: float | None
    last_read_at: float | None
    recent_msg_ids: list[str]


# ============================================================================
# _AgentState — mutable internal per-agent storage (not exported)
# ============================================================================


class _AgentState(TypedDict):
    unread: int
    last_sent_at: float | None
    last_read_at: float | None
    recent_msg_ids: deque[str]


# ============================================================================
# InboxStateAggregatorImpl — concrete aggregator (implements InboxState Protocol)
# ============================================================================


class InboxStateAggregatorImpl:
    """Concrete per-agent inbox state aggregator. Implements
    artemis._interfaces.InboxState structurally.

    Single instance per daemon process; per-agent state lives in an
    internal dict keyed by agent_id. Methods are synchronous and
    cooperatively safe under the single daemon event loop.
    """

    def __init__(self) -> None:
        # agent_id → mutable internal state. We store as a plain dict here
        # rather than TypedDict because TypedDict doesn't constrain
        # mutation semantics; get_state() materializes the public
        # InboxStateRecord shape on read.
        self._state: dict[str, _AgentState] = {}

    def _ensure(self, agent_id: str) -> _AgentState:
        if agent_id not in self._state:
            self._state[agent_id] = _AgentState(
                unread=0,
                last_sent_at=None,
                last_read_at=None,
                recent_msg_ids=deque(maxlen=RECENT_MSG_IDS_CAP),
            )
        return self._state[agent_id]

    # === InboxState Protocol implementation ===

    def record_message_sent(
        self,
        target: str,
        msg_id: str,
        sender: str,
        at: float,
    ) -> None:
        """Called by G3 event_rebroadcast on inbound MESSAGE_SENT events.
        Increments target's unread; sets target's last_sent_at; appends
        msg_id to target's recent_msg_ids (FIFO-capped at
        RECENT_MSG_IDS_CAP). `sender` is logged at DEBUG for trace
        visibility but not stored (D19 shape doesn't carry per-message
        sender; tail callers cross-reference Hermes audit if needed)."""
        state = self._ensure(target)
        state["unread"] += 1
        state["last_sent_at"] = at
        state["recent_msg_ids"].append(msg_id)
        _log.debug(
            "MESSAGE_SENT target=%s msg_id=%s sender=%s at=%s",
            target,
            msg_id,
            sender,
            at,
        )

    def record_message_read(
        self,
        reader: str,
        msg_id: str,
        read_at: float,
    ) -> None:
        """Called by G3 event_rebroadcast on inbound MESSAGE_READ events.
        `reader` is the originator of the MESSAGE_READ event (the agent
        who called read_message MCP tool — i.e., the agent who received
        and read the message). Decrements reader's unread (floored at 0);
        updates reader's last_read_at. `msg_id` is logged at DEBUG; the
        aggregator does NOT remove the msg from recent_msg_ids (that list
        is "recent" not "unread")."""
        state = self._ensure(reader)
        state["unread"] = max(0, state["unread"] - 1)
        state["last_read_at"] = read_at
        _log.debug("MESSAGE_READ reader=%s msg_id=%s read_at=%s", reader, msg_id, read_at)

    def get_state(self, agent_id: str) -> InboxStateRecord:
        """Return the D19-shape inbox state for agent_id. If the agent
        has no recorded events yet, returns a fresh zero-state record
        (unread=0, last_*_at=None, recent_msg_ids=[]) — does NOT raise
        and does NOT return None. Callers (MCP resource handler) get a
        well-formed JSON shape unconditionally."""
        state = self._ensure(agent_id)
        return InboxStateRecord(
            unread=state["unread"],
            last_sent_at=state["last_sent_at"],
            last_read_at=state["last_read_at"],
            recent_msg_ids=list(state["recent_msg_ids"]),
        )

    def reconcile(
        self,
        agent_id: str,
        snapshot: InboxStateRecord,
    ) -> int:
        """Called by G4 reconciliation on the 60s snapshot tick. Compares
        the aggregator's current state for agent_id against the
        authoritative Hermes snapshot and REPLACES the aggregator's state
        with the snapshot. Returns the drift count: 0 if every field
        matched (no drift), 1 if any field differed (the caller emits
        `hermes_state_drift_detected` only on drift > 0).

        Drift definition (sealed):
          - unread mismatch → drift.
          - last_sent_at / last_read_at mismatch (including None vs value)
            → drift.
          - recent_msg_ids set-mismatch (order-insensitive set diff) →
            drift. Ordering differences alone do NOT count as drift —
            FIFO ordering is local-only and not part of Hermes's
            authoritative shape.

        Hermes is authoritative on conflict; the aggregator does NOT push
        back. Logs WARN with the per-field diff when drift > 0."""
        current = self._ensure(agent_id)
        drift = int(
            current["unread"] != snapshot["unread"]
            or current["last_sent_at"] != snapshot["last_sent_at"]
            or current["last_read_at"] != snapshot["last_read_at"]
            or set(current["recent_msg_ids"]) != set(snapshot["recent_msg_ids"])
        )
        if drift:
            _log.warning(
                "hermes_state_drift_detected agent_id=%s "
                "unread=%s->%s last_sent_at=%s->%s last_read_at=%s->%s "
                "recent_msg_ids_diff=%s",
                agent_id,
                current["unread"],
                snapshot["unread"],
                current["last_sent_at"],
                snapshot["last_sent_at"],
                current["last_read_at"],
                snapshot["last_read_at"],
                set(current["recent_msg_ids"]).symmetric_difference(snapshot["recent_msg_ids"]),
            )
        self._state[agent_id] = _AgentState(
            unread=snapshot["unread"],
            last_sent_at=snapshot["last_sent_at"],
            last_read_at=snapshot["last_read_at"],
            recent_msg_ids=deque(snapshot["recent_msg_ids"], maxlen=RECENT_MSG_IDS_CAP),
        )
        return drift

    def list_known_agents(self) -> list[str]:
        """Return a sorted list of agent_ids that have entries in the
        aggregator's internal state. Used by G4 reconciliation
        (argus/hermes/reconciliation.py) to enumerate which agents to
        snapshot-pull on each 60s tick.

        Note: G4 reconciliation drives off this list, NOT off a fresh
        agent-list admin RPC. Rationale: G4's job is to detect drift in
        Argus's aggregated state vs Hermes — agents Argus has never
        observed have no baseline aggregated state to drift FROM; their
        drift cannot be detected. When such agents emit their first
        MESSAGE_SENT / MESSAGE_READ event through G3, normal aggregation
        kicks in and they appear in this list on subsequent ticks.
        """
        return sorted(self._state.keys())


# ============================================================================
# Factory — create_inbox_state_aggregator
# ============================================================================


def create_inbox_state_aggregator() -> InboxStateAggregatorImpl:
    """Construct an InboxStateAggregatorImpl. No constructor args — the
    aggregator has no external dependencies (no DB, no IPC, no callbacks).

    Daemon-startup wiring (path-a follow-up, PM-Argus scope post-G land):
    a single InboxStateAggregatorImpl instance is created here and passed
    to G3's event_rebroadcast (writer) + G4's reconciliation task
    (writer/reader) + the mcp://sessions/{agent_id}/inbox MCP resource
    handler (reader).
    """
    return InboxStateAggregatorImpl()
