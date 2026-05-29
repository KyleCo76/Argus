"""Hermes-event → Argus-control-plane translator for Phase G.

Receives callback events from artemis/hermes/admin_socket_client.py (G.1)
via a single registered callback. Dispatches by event_kind prefix:

  - "audit:MESSAGE_SENT"  → updates InboxState (record_message_sent) +
                            broadcasts "hermes.message_sent" on EventBus
  - "audit:MESSAGE_READ"  → updates InboxState (record_message_read) +
                            broadcasts "hermes.message_read" on EventBus
  - "audit:AGENT_REGISTERED"   → broadcasts "hermes.agent_registered"
                                 (NO InboxState mutation; not inbox-relevant)
  - "audit:AGENT_UNREGISTERED" → broadcasts "hermes.agent_unregistered"
                                 (NO InboxState mutation)
  - "admin_socket:disconnected" → broadcasts
                                  "hermes_admin_socket_disconnected"
  - "admin_socket:reconnected"  → broadcasts
                                  "hermes_admin_socket_reconnected"

NOT in this module's scope:
  - The 7th Phase G event `hermes_state_drift_detected` is emitted by
    G.4 (argus/hermes/reconciliation.py). G3 broadcasts only 6 topics.
  - Outgoing Hermes message sending (v1 Argus is CONSUMER-only per plan
    §G inviolables; send_message remains a Hermes-native sidecar tool).

Hermes audit payload shapes consumed (verified against Hermes source
2026-05-18; orchestrator v1):

  audit:MESSAGE_SENT  (orchestrator/daemon/router.py:458 — unicast +
                      broadcast variants):
    audit record's agent_id field = sender_id (NOT target)
    audit record's payload dict (unicast):
      {message_type, msg_id, sender, target}
    audit record's payload dict (broadcast target='*' variant):
      {message_type, sender, target='*', broadcast_targets: list}
    *** CRITICAL ***: for InboxState.record_message_sent, the
    `target` arg is the audit record's payload["target"] (the
    recipient), NOT the audit record's agent_id. For broadcasts
    (target='*'), iterate payload["broadcast_targets"] and call
    record_message_sent once per target.

  audit:MESSAGE_READ  (orchestrator/wrapper/mcp_server.py:425 —
                      emitted by the reader's sidecar on read_message
                      MCP tool call):
    audit record's agent_id field = reader (the agent who read).
    audit record's payload dict:
      {message_id, sender, msg_type, content_length}
    *** NAMING MISMATCH ***: payload uses `message_id` here, NOT
    `msg_id` (the MESSAGE_SENT payload uses `msg_id`). Worker must
    handle both keys: prefer "msg_id" then fall back to "message_id".

  audit:AGENT_REGISTERED / AGENT_UNREGISTERED:
    audit record's agent_id field = the registered/unregistered agent.
    payload shape is opaque to G3 — passed through verbatim in the
    broadcast event_data.

Argus control-plane broadcast event_data shape (sealed v1 RPC; v2-compat
discipline applies — v2 Hermes-as-plugin migration MUST be able to emit
the same shape without breakage):

  hermes.message_sent: {
    msg_id: str, target: str, sender: str, at: float,
    message_type: str | None, content: str
  }
  content: first ≤1024 chars of message body (Unicode ellipsis appended
  on truncation); empty string if audit payload omits content field.
  hermes.message_read: {
    msg_id: str, reader: str, sender: str | None,
    read_at: float, message_type: str | None
  }
  hermes.agent_registered: {
    agent_id: str, at: float, raw_payload: dict
  }
  hermes.agent_unregistered: {
    agent_id: str, at: float, raw_payload: dict
  }
  hermes_admin_socket_disconnected: {
    at: float, reason: str
  }
  hermes_admin_socket_reconnected: {
    at: float, downtime_s: float
  }

Sealed invariants (do NOT relax):
  - on_event MUST NOT raise on payload-shape variance. Hermes audit
    records that are missing expected fields are logged WARN + dropped
    (do NOT crash the G1 poll loop which awaits this callback).
  - InboxState mutations are sequenced BEFORE EventBus broadcast within
    the same on_event call. Rationale: a plugin subscriber receiving
    hermes.message_sent should be able to immediately query the inbox
    state via MCP resource and see the increment reflected.
  - Broadcasts are awaited (await event_bus.broadcast(...)) — NOT
    fire-and-forget. EventBus handles per-subscriber concurrent
    fan-out internally; G3 does NOT spawn its own task per broadcast.
  - For MESSAGE_SENT broadcasts (target='*' in Hermes payload), G3
    issues ONE record_message_sent per broadcast_target AND ONE
    hermes.message_sent broadcast per broadcast_target. Each broadcast
    target gets its own typed event so plugin filters (e.g., Workforce
    Signal B's recipient=parent filter) work on a per-recipient basis.
"""

from __future__ import annotations

import logging
from typing import Any

from artemis._interfaces import EventBus, InboxState

_log = logging.getLogger(__name__)

_CONTENT_MAX = 1024


def _extract_content(payload: dict[str, Any]) -> str:
    """Return first ≤1024 chars of message body from a MESSAGE_SENT payload.

    Handles str and bytes; appends '…' on truncation; returns '' on absence.
    """
    raw = payload.get("content", "")
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.decode("utf-8", errors="replace")
        except Exception:
            return ""
    if not isinstance(raw, str):
        return ""
    if len(raw) > _CONTENT_MAX:
        return raw[:_CONTENT_MAX] + "…"
    return raw


# ============================================================================
# Topic constants — sealed at plan §G line 802
# ============================================================================


TOPIC_MESSAGE_SENT: str = "hermes.message_sent"
TOPIC_MESSAGE_READ: str = "hermes.message_read"
TOPIC_AGENT_REGISTERED: str = "hermes.agent_registered"
TOPIC_AGENT_UNREGISTERED: str = "hermes.agent_unregistered"
TOPIC_ADMIN_SOCKET_DISCONNECTED: str = "hermes_admin_socket_disconnected"
TOPIC_ADMIN_SOCKET_RECONNECTED: str = "hermes_admin_socket_reconnected"


# ============================================================================
# EventRebroadcasterImpl — concrete translator (Protocol surface optional)
# ============================================================================


class EventRebroadcasterImpl:
    """Concrete Hermes-event → Argus-control-plane translator.

    Single instance per daemon process; holds references to:
      - inbox_state: G2's InboxState aggregator (writer access on
        MESSAGE_SENT / MESSAGE_READ records).
      - event_bus: F.3's EventBus (broadcasts on the 6 Phase G topics
        owned by this module).

    Lifecycle:
      - Constructed via factory create_event_rebroadcaster(...).
      - Daemon-startup wiring (PM-Argus path-a follow-up post-G land)
        passes the InboxState + EventBus instances and registers
        self.on_event with G1's AdminSocketClient:
            rebroadcaster = create_event_rebroadcaster(
                inbox_state=_inbox_state,
                event_bus=_event_bus,
            )
            admin_client.register_callback(rebroadcaster.on_event)
      - No start()/stop() lifecycle methods — pure callback consumer;
        G1's start/stop owns the run loop.
    """

    def __init__(
        self,
        *,
        inbox_state: InboxState,
        event_bus: EventBus,
    ) -> None:
        self._inbox_state = inbox_state
        self._event_bus = event_bus

    async def on_event(
        self,
        event_kind: str,
        event_data: dict[str, Any],
    ) -> None:
        """Single entry point — registered with G1's AdminSocketClient.

        Dispatches by event_kind prefix:
          - "audit:..."        → _handle_audit_record
          - "admin_socket:..." → _handle_admin_socket_op

        MUST NOT raise on payload variance — invalid records are logged
        WARN and dropped to protect G1's poll loop."""
        try:
            prefix, _, rest = event_kind.partition(":")
            if prefix == "audit":
                await self._handle_audit_record(rest, event_data)
            elif prefix == "admin_socket":
                await self._handle_admin_socket_op(rest, event_data)
            else:
                _log.warning("on_event: unknown event_kind prefix %r", event_kind)
        except Exception:
            _log.warning(
                "on_event: unhandled exception for %r", event_kind, exc_info=True
            )

    async def _handle_audit_record(
        self,
        event_type: str,
        record: dict[str, Any],
    ) -> None:
        """Handle an audit:<EVENT_TYPE> kind. `record` is the audit
        record dict with fields {event_type, agent_id, trace_id,
        timestamp (float epoch), payload}."""
        if event_type == "MESSAGE_SENT":
            await self._on_message_sent(record)
        elif event_type == "MESSAGE_READ":
            await self._on_message_read(record)
        elif event_type == "AGENT_REGISTERED":
            await self._on_agent_registered(record)
        elif event_type == "AGENT_UNREGISTERED":
            await self._on_agent_unregistered(record)
        else:
            _log.warning("_handle_audit_record: unknown event_type %r", event_type)

    async def _on_message_sent(self, record: dict[str, Any]) -> None:
        """Handle MESSAGE_SENT audit record. Updates InboxState +
        broadcasts hermes.message_sent. Handles unicast + broadcast
        (target='*') variants."""
        payload = record["payload"]
        ts = record["timestamp"]
        sender = payload.get("sender") or record.get("agent_id", "")
        message_type = payload.get("message_type")
        target = payload.get("target")
        msg_id = payload.get("msg_id")
        content = _extract_content(payload)

        if target == "*":
            for t in payload.get("broadcast_targets", []):
                self._inbox_state.record_message_sent(
                    target=t, msg_id=msg_id or "", sender=sender, at=ts
                )
                await self._event_bus.broadcast(
                    TOPIC_MESSAGE_SENT,
                    {
                        "msg_id": msg_id,
                        "target": t,
                        "sender": sender,
                        "at": ts,
                        "message_type": message_type,
                        "content": content,
                    },
                )
            return

        # unicast
        if target is None or msg_id is None:
            _log.warning("MESSAGE_SENT missing target/msg_id: %r", record)
            return
        self._inbox_state.record_message_sent(
            target=target, msg_id=msg_id, sender=sender, at=ts
        )
        await self._event_bus.broadcast(
            TOPIC_MESSAGE_SENT,
            {
                "msg_id": msg_id,
                "target": target,
                "sender": sender,
                "at": ts,
                "message_type": message_type,
                "content": content,
            },
        )

    async def _on_message_read(self, record: dict[str, Any]) -> None:
        """Handle MESSAGE_READ audit record. Updates InboxState +
        broadcasts hermes.message_read. Handles msg_id/message_id key
        mismatch in Hermes audit payload."""
        payload = record["payload"]
        ts = record["timestamp"]
        reader = record["agent_id"]
        msg_id = payload.get("msg_id") or payload.get("message_id")
        sender = payload.get("sender")
        message_type = payload.get("msg_type") or payload.get("message_type")
        if msg_id is None:
            _log.warning("MESSAGE_READ missing msg_id/message_id: %r", record)
            return
        self._inbox_state.record_message_read(
            reader=reader, msg_id=msg_id, read_at=ts
        )
        await self._event_bus.broadcast(
            TOPIC_MESSAGE_READ,
            {
                "msg_id": msg_id,
                "reader": reader,
                "sender": sender,
                "read_at": ts,
                "message_type": message_type,
            },
        )

    async def _on_agent_registered(self, record: dict[str, Any]) -> None:
        """Handle AGENT_REGISTERED audit record. NO InboxState mutation
        — this event signals lifecycle, not inbox activity. Just
        broadcast."""
        await self._event_bus.broadcast(
            TOPIC_AGENT_REGISTERED,
            {
                "agent_id": record["agent_id"],
                "at": record["timestamp"],
                "raw_payload": record.get("payload", {}),
            },
        )

    async def _on_agent_unregistered(self, record: dict[str, Any]) -> None:
        """Handle AGENT_UNREGISTERED audit record. NO InboxState
        mutation."""
        await self._event_bus.broadcast(
            TOPIC_AGENT_UNREGISTERED,
            {
                "agent_id": record["agent_id"],
                "at": record["timestamp"],
                "raw_payload": record.get("payload", {}),
            },
        )

    async def _handle_admin_socket_op(
        self,
        op_kind: str,
        op_data: dict[str, Any],
    ) -> None:
        """Handle admin_socket:<KIND> operational events. Direct
        broadcast — no inbox state mutation."""
        if op_kind == "disconnected":
            await self._event_bus.broadcast(TOPIC_ADMIN_SOCKET_DISCONNECTED, op_data)
        elif op_kind == "reconnected":
            await self._event_bus.broadcast(TOPIC_ADMIN_SOCKET_RECONNECTED, op_data)
        else:
            _log.warning("_handle_admin_socket_op: unknown op_kind %r", op_kind)


# ============================================================================
# Factory — create_event_rebroadcaster
# ============================================================================


def create_event_rebroadcaster(
    *,
    inbox_state: InboxState,
    event_bus: EventBus,
) -> EventRebroadcasterImpl:
    """Construct an EventRebroadcasterImpl with explicit dependency
    injection. Daemon-startup wiring (PM-Argus path-a follow-up post-G
    land) calls this and registers on_event with the AdminSocketClient.
    """
    return EventRebroadcasterImpl(
        inbox_state=inbox_state,
        event_bus=event_bus,
    )
