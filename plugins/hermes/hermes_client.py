"""Hermes plugin broker-client foundation — P-W1 deliverable.

Single privileged BROKER connection around Hermes's surface (AGREED §1).
P-W2 (send/read), P-W3 (internal-send/scheduling), P-W5 (dlq) all call THIS module.
This module OWNS shape constants and enums — other workers import from here, do NOT re-declare.
"""
from __future__ import annotations

import json
import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Protocol, runtime_checkable

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.shared.exceptions import McpError
from mcp.types import TextContent, TextResourceContents
from pydantic import AnyUrl, BaseModel

from artemis.errors import RejectError
from artemis.plugin.hermes_name_resolver import AgentId

_log = logging.getLogger(__name__)

_DEFAULT_LIMIT: int = 50


# ---------------------------------------------------------------------------
# Status/shape constants — P-W1 owns; other workers import from here
# ---------------------------------------------------------------------------


class SendState(str, Enum):
    pending = "pending"
    ack = "ack"
    failed = "failed"


class ReadState(str, Enum):
    unread = "unread"
    read = "read"


# ---------------------------------------------------------------------------
# Result models (AGREED §1.1)
# ---------------------------------------------------------------------------


class SendResult(BaseModel):
    msg_id: str
    send_state: SendState
    seq: int
    recipient_uuid: AgentId
    ts: float


class ReadResult(BaseModel):
    msg_id: str
    sender_uuid: AgentId
    recipient_uuid: AgentId
    content: str
    seq: int
    ts: float
    read_state: ReadState


class RegisterResult(BaseModel):
    hermes_id: AgentId
    registered: bool
    prior_connection_evicted: bool
    inbox_unread: int


class ReassignResult(BaseModel):
    reassigned: bool
    hermes_id: AgentId
    prior_session_id: str | None


# ---------------------------------------------------------------------------
# Container row models (AGREED §1.2 inbox / §2 DLQ)
# ---------------------------------------------------------------------------


class InboxRow(BaseModel):
    msg_id: str
    sender_uuid: AgentId
    recipient_uuid: AgentId
    preview: str  # ~100 chars, CR-stripped
    seq: int
    ts: float
    read_state: ReadState


class DlqRow(BaseModel):
    msg_id: str
    recipient_uuid: AgentId
    preview: str
    seq: int
    ts: float
    send_attempts: int


# ---------------------------------------------------------------------------
# HermesTransport protocol — the wire seam
# ---------------------------------------------------------------------------


@runtime_checkable
class HermesTransport(Protocol):
    """Transport seam injected into HermesBrokerClient.

    HermesBrokerClient calls these methods; impls provide the wire (live or fake).
    All transport_* methods return raw dicts matching the agreed Hermes surface shape.
    """

    async def transport_send(
        self, sender_uuid: str, recipient_uuid: str, content: str
    ) -> dict: ...

    async def transport_read(self, message_uuid: str) -> dict: ...

    async def transport_register(
        self, session_id: str, hermes_id: str, correlation_token: str
    ) -> dict: ...

    async def transport_reassign(self, session_id: str, hermes_id: str) -> dict: ...

    async def transport_view_inbox(
        self,
        hermes_id: str,
        state: str,
        limit: int,
        before_seq: int | None,
    ) -> list[dict]: ...

    async def transport_dlq(self, sender_uuid: str, limit: int) -> list[dict]: ...


# ---------------------------------------------------------------------------
# LiveHermesTransport — real streamable-HTTP MCP broker client
# ---------------------------------------------------------------------------


class LiveHermesTransport:
    """Live HTTP/MCP transport for the Hermes server (BROKER connection).

    Per-call connection model: open streamablehttp_client → ClientSession →
    initialize() → call/read → close on every method call. Correctness-first
    for localhost e2e; persistent sessions are a later optimization.

    Auth: X-Hermes-Broker header carries the broker secret on every request.
    """

    def __init__(self, base_url: str, broker_secret: str) -> None:
        if not broker_secret or not broker_secret.strip():
            _log.warning(
                "LiveHermesTransport: blank broker_secret rejected (len=%d)",
                len(broker_secret),
            )
            raise RejectError(
                reason="hermes_broker_secret_blank",
                human_message="broker_secret must be non-empty and non-blank.",
                correction_hint=(
                    "Pass the same secret injected into 'hermes serve --broker-secret'. "
                    "A blank secret is fail-OPEN-adjacent and is rejected at construction."
                ),
            )
        self._base_url = base_url
        self._broker_secret = broker_secret

    async def _call_tool(self, name: str, arguments: dict) -> dict:
        """Open a per-call broker connection, call a tool, return result dict."""
        headers = {"X-Hermes-Broker": self._broker_secret}
        try:
            async with streamablehttp_client(self._base_url, headers=headers) as (rs, ws, _):
                async with ClientSession(rs, ws) as session:
                    await session.initialize()
                    result = await session.call_tool(name, arguments=arguments)
        except McpError as exc:
            _log.warning(
                "LiveHermesTransport: protocol error calling %s (endpoint len=%d): %s",
                name,
                len(self._base_url),
                exc,
            )
            raise RejectError(
                reason="hermes_protocol_error",
                human_message=str(exc),
                correction_hint="MCP protocol error; check server health and connectivity.",
            ) from exc
        except RejectError:
            raise
        except Exception as exc:
            _log.warning(
                "LiveHermesTransport: transport error calling %s (endpoint len=%d): %s",
                name,
                len(self._base_url),
                exc,
            )
            raise RejectError(
                reason="hermes_protocol_error",
                human_message=str(exc),
                correction_hint="Transport error; check server health and connectivity.",
            ) from exc

        if result.isError:
            err_text = " ".join(
                c.text for c in result.content if isinstance(c, TextContent)
            ).strip()
            _log.warning(
                "LiveHermesTransport: server error from %s (endpoint len=%d): %s",
                name,
                len(self._base_url),
                err_text,
            )
            raise RejectError(
                reason="hermes_tool_error",
                human_message=err_text,
                correction_hint="server rejected the call; see human_message",
            )

        # Prefer structuredContent (already a dict); fall back to JSON-decoding first TextContent
        if result.structuredContent is not None:
            return result.structuredContent
        for item in result.content:
            if isinstance(item, TextContent):
                return json.loads(item.text)
        raise RejectError(
            reason="hermes_malformed_result",
            human_message=f"tool {name!r} returned empty/unparseable content",
            correction_hint="Expected structuredContent or TextContent with JSON.",
        )

    def _validate_keys(self, name: str, data: dict, required: list[str]) -> None:
        missing = [k for k in required if k not in data]
        if missing:
            raise RejectError(
                reason="hermes_malformed_result",
                human_message=f"tool {name!r} response missing keys: {missing}",
                correction_hint="Server response does not match the AGREED shape.",
            )

    async def _read_resource(self, uri: str) -> list[dict]:
        """Open a per-call broker connection, read a resource, unwrap rows list."""
        headers = {"X-Hermes-Broker": self._broker_secret}
        try:
            async with streamablehttp_client(self._base_url, headers=headers) as (rs, ws, _):
                async with ClientSession(rs, ws) as session:
                    await session.initialize()
                    result = await session.read_resource(AnyUrl(uri))
        except McpError as exc:
            _log.warning(
                "LiveHermesTransport: protocol error reading resource (endpoint len=%d): %s",
                len(self._base_url),
                exc,
            )
            raise RejectError(
                reason="hermes_protocol_error",
                human_message=str(exc),
                correction_hint="MCP protocol error; check server health and connectivity.",
            ) from exc
        except RejectError:
            raise
        except Exception as exc:
            _log.warning(
                "LiveHermesTransport: transport error reading resource (endpoint len=%d): %s",
                len(self._base_url),
                exc,
            )
            raise RejectError(
                reason="hermes_protocol_error",
                human_message=str(exc),
                correction_hint="Transport error; check server health and connectivity.",
            ) from exc

        if not result.contents:
            raise RejectError(
                reason="hermes_malformed_result",
                human_message=f"resource {uri!r} returned empty contents",
                correction_hint="Expected JSON-encoded resource contents.",
            )
        first_content = result.contents[0]
        if not isinstance(first_content, TextResourceContents):
            raise RejectError(
                reason="hermes_malformed_result",
                human_message=f"resource {uri!r} returned non-text content",
                correction_hint="Expected TextResourceContents with JSON-encoded body.",
            )
        data = json.loads(first_content.text)
        if "rows" not in data:
            raise RejectError(
                reason="hermes_malformed_result",
                human_message=f"resource {uri!r} response missing 'rows' key",
                correction_hint="Expected wrapper {rows, count} shape (AGREED §shape-deltas b).",
            )
        return data["rows"]

    async def transport_send(
        self, sender_uuid: str, recipient_uuid: str, content: str
    ) -> dict:
        data = await self._call_tool(
            "hermes_message",
            {"sender_uuid": sender_uuid, "recipient_uuid": recipient_uuid, "content": content},
        )
        self._validate_keys(
            "hermes_message", data, ["msg_id", "send_state", "seq", "recipient_uuid", "ts"]
        )
        return data

    async def transport_read(self, message_uuid: str) -> dict:
        data = await self._call_tool("hermes_read", {"message_uuid": message_uuid})
        self._validate_keys(
            "hermes_read",
            data,
            ["msg_id", "sender_uuid", "recipient_uuid", "content", "seq", "ts", "read_state"],
        )
        return data

    async def transport_register(
        self, session_id: str, hermes_id: str, correlation_token: str
    ) -> dict:
        data = await self._call_tool(
            "hermes_register",
            {
                "session_id": session_id,
                "hermes_id": hermes_id,
                "correlation_token": correlation_token,
            },
        )
        self._validate_keys(
            "hermes_register",
            data,
            ["hermes_id", "registered", "prior_connection_evicted", "inbox_unread"],
        )
        return data

    async def transport_reassign(self, session_id: str, hermes_id: str) -> dict:
        data = await self._call_tool(
            "hermes_reassign",
            {"session_id": session_id, "hermes_id": hermes_id},
        )
        self._validate_keys(
            "hermes_reassign", data, ["reassigned", "hermes_id", "prior_session_id"]
        )
        return data

    async def transport_view_inbox(
        self,
        hermes_id: str,
        state: str,
        limit: int,
        before_seq: int | None,
    ) -> list[dict]:
        uri = f"hermes://inbox/{hermes_id}?state={state}&limit={limit}"
        if before_seq is not None:
            uri += f"&before_seq={before_seq}"
        return await self._read_resource(uri)

    async def transport_dlq(self, sender_uuid: str, limit: int) -> list[dict]:
        return await self._read_resource(f"hermes://dlq/{sender_uuid}?limit={limit}")


# ---------------------------------------------------------------------------
# FakeHermesTransport — in-memory test double
# ---------------------------------------------------------------------------


@dataclass
class _FakeMsg:
    msg_id: str
    sender_uuid: str
    recipient_uuid: str
    content: str
    seq: int
    ts: float
    send_state: str
    read_state: str  # mutable — transport_read() flips unread→read


@dataclass
class _FakeDlqEntry:
    sender_uuid: str  # filtering key; not emitted in wire response
    msg_id: str
    recipient_uuid: str
    preview: str
    seq: int
    ts: float
    send_attempts: int


class FakeHermesTransport:
    """In-memory test double honoring AGREED single-status-one-row + msg_id + ordering shapes.

    - transport_send() mints uuid4 msg_id (Hermes-assigned, never client-assigned).
    - Per-recipient monotonic seq.
    - Single-status store: transport_read() mutates the same row that view_inbox reads.
    - view_inbox is read-state-neutral (NEVER mutates read_state).
    - DLQ entries injected via inject_dlq_entry() for test setup.
    """

    def __init__(self) -> None:
        self._messages: dict[str, _FakeMsg] = {}
        self._seq_counters: dict[str, int] = {}
        self._registrations: dict[str, tuple[str, str]] = {}  # session_id → (hermes_id, token)
        self._dlq_entries: list[_FakeDlqEntry] = []

    def inject_dlq_entry(
        self,
        *,
        sender_uuid: str,
        msg_id: str,
        recipient_uuid: str,
        preview: str,
        seq: int,
        ts: float,
        send_attempts: int = 3,
    ) -> None:
        """Pre-populate a DLQ entry for test setup (sender_uuid used for filtering)."""
        self._dlq_entries.append(
            _FakeDlqEntry(
                sender_uuid=sender_uuid,
                msg_id=msg_id,
                recipient_uuid=recipient_uuid,
                preview=preview,
                seq=seq,
                ts=ts,
                send_attempts=send_attempts,
            )
        )

    async def transport_send(
        self, sender_uuid: str, recipient_uuid: str, content: str
    ) -> dict:
        msg_id = str(uuid.uuid4())
        seq = self._seq_counters.get(recipient_uuid, 0) + 1
        self._seq_counters[recipient_uuid] = seq
        ts = time.time()
        self._messages[msg_id] = _FakeMsg(
            msg_id=msg_id,
            sender_uuid=sender_uuid,
            recipient_uuid=recipient_uuid,
            content=content,
            seq=seq,
            ts=ts,
            send_state="ack",
            read_state="unread",
        )
        return {
            "msg_id": msg_id,
            "send_state": "ack",
            "seq": seq,
            "recipient_uuid": recipient_uuid,
            "ts": ts,
        }

    async def transport_read(self, message_uuid: str) -> dict:
        msg = self._messages.get(message_uuid)
        if msg is None:
            raise RejectError(
                reason="message_not_found",
                human_message=f"message {message_uuid!r} not found",
                correction_hint="use the msg_id returned by send()",
            )
        # Single-status store: mutate in place — same row read by view_inbox (AGREED §1.4)
        msg.read_state = "read"
        return {
            "msg_id": msg.msg_id,
            "sender_uuid": msg.sender_uuid,
            "recipient_uuid": msg.recipient_uuid,
            "content": msg.content,
            "seq": msg.seq,
            "ts": msg.ts,
            "read_state": "read",
        }

    async def transport_register(
        self, session_id: str, hermes_id: str, correlation_token: str
    ) -> dict:
        prior_evicted = session_id in self._registrations
        inbox_unread = sum(
            1
            for m in self._messages.values()
            if m.recipient_uuid == hermes_id and m.read_state == "unread"
        )
        self._registrations[session_id] = (hermes_id, correlation_token)
        return {
            "hermes_id": hermes_id,
            "registered": True,
            "prior_connection_evicted": prior_evicted,
            "inbox_unread": inbox_unread,
        }

    async def transport_reassign(self, session_id: str, hermes_id: str) -> dict:
        prior: str | None = None
        if session_id in self._registrations:
            prior = self._registrations[session_id][0]
        self._registrations[session_id] = (hermes_id, "")
        return {
            "reassigned": True,
            "hermes_id": hermes_id,
            "prior_session_id": prior,
        }

    async def transport_view_inbox(
        self,
        hermes_id: str,
        state: str,
        limit: int,
        before_seq: int | None,
    ) -> list[dict]:
        # CRITICAL: never mutates read_state — view_inbox is read-state-neutral (AGREED §1.2)
        rows = [m for m in self._messages.values() if m.recipient_uuid == hermes_id]
        if state == "unread":
            rows = [m for m in rows if m.read_state == "unread"]
        elif state == "read":
            rows = [m for m in rows if m.read_state == "read"]
        # state == "all": no filter
        if before_seq is not None:
            rows = [m for m in rows if m.seq < before_seq]
        rows.sort(key=lambda m: m.seq)
        rows = rows[:limit]
        return [
            {
                "msg_id": m.msg_id,
                "sender_uuid": m.sender_uuid,
                "recipient_uuid": m.recipient_uuid,
                "preview": m.content[:100].replace("\r", ""),
                "seq": m.seq,
                "ts": m.ts,
                "read_state": m.read_state,
            }
            for m in rows
        ]

    async def transport_dlq(self, sender_uuid: str, limit: int) -> list[dict]:
        matching = [e for e in self._dlq_entries if e.sender_uuid == sender_uuid]
        return [
            {
                "msg_id": e.msg_id,
                "recipient_uuid": e.recipient_uuid,
                "preview": e.preview,
                "seq": e.seq,
                "ts": e.ts,
                "send_attempts": e.send_attempts,
            }
            for e in matching[:limit]
        ]


# ---------------------------------------------------------------------------
# HermesBrokerClient — the broker connection wrapper
# ---------------------------------------------------------------------------


class HermesBrokerClient:
    """Privileged broker connection around Hermes's surface (AGREED §1).

    P-ASSERTS:
    - msg_id passthrough: send() and read() assert transport returned a non-empty msg_id;
      there is no msg_id-minting path anywhere in this client (AGREED §1.3).
    - Sender attribution: send() takes explicit sender_uuid; caller (P-W2) MUST set it
      from caller_ctx.agent_id — never from caller-supplied input (AGREED §3 / #60-B).
    - Single-status source: status always read from Hermes; this client maintains no cache.
    - Never silently fail: every rejection raises RejectError (AGREED §1 / artemis.errors).
    - No message_type/urgency: pure binary reachability (V2 cruft dropped).
    """

    def __init__(self, transport: HermesTransport) -> None:
        self._transport = transport

    @staticmethod
    def generate_correlation_token() -> str:
        """Generate a per-session correlation token (AGREED §4 — broker generates it)."""
        return secrets.token_hex(16)

    async def send(
        self,
        sender_uuid: AgentId,
        recipient_uuid: AgentId,
        content: str,
    ) -> SendResult:
        """Send a message AS sender_uuid TO recipient_uuid via hermes_message.

        The broker is the SOLE sender. Caller (P-W2) MUST set sender_uuid from
        caller_ctx.agent_id — never from caller-supplied input (AGREED §3 / #60-B).
        Sessions hold channel-only connections; there is no non-broker hermes_message path.
        """
        raw = await self._transport.transport_send(
            str(sender_uuid), str(recipient_uuid), content
        )
        # P-ASSERT: msg_id passthrough — client has no msg_id-minting path (AGREED §1.3)
        if not raw.get("msg_id"):
            raise RejectError(
                reason="transport_missing_msg_id",
                human_message="transport did not return a msg_id",
                correction_hint="Hermes must assign and return msg_id on every send (AGREED §1.3)",
            )
        return SendResult.model_validate(raw)

    async def read(self, message_uuid: str) -> ReadResult:
        """Read a message via hermes_read. The ONLY unread→read transition (AGREED §1.1)."""
        raw = await self._transport.transport_read(message_uuid)
        # P-ASSERT: msg_id echoed by transport, not synthesized here (AGREED §1.3)
        if not raw.get("msg_id"):
            raise RejectError(
                reason="transport_missing_msg_id",
                human_message="transport did not return a msg_id in read response",
                correction_hint="Hermes must echo msg_id in the read response (AGREED §1.3)",
            )
        return ReadResult.model_validate(raw)

    async def register(
        self,
        session_id: str,
        hermes_id: AgentId,
        correlation_token: str,
    ) -> RegisterResult:
        """Register session_id→hermes_id with broker-generated correlation_token (AGREED §4)."""
        raw = await self._transport.transport_register(
            session_id, str(hermes_id), correlation_token
        )
        return RegisterResult.model_validate(raw)

    async def reassign(
        self,
        session_id: str,
        hermes_id: AgentId,
    ) -> ReassignResult:
        """PRIVILEGED — broker only. Re-point session_id→hermes_id for inbox continuity."""
        raw = await self._transport.transport_reassign(session_id, str(hermes_id))
        return ReassignResult.model_validate(raw)

    async def view_inbox(
        self,
        hermes_id: AgentId,
        *,
        state: str = "unread",
        limit: int = _DEFAULT_LIMIT,
        before_seq: int | None = None,
    ) -> list[InboxRow]:
        """Browse hermes://inbox/{hermes_id} resource. Read-state-neutral.

        Browsing NEVER marks messages read — only read() does (AGREED §1.2).
        Broker may view any hermes_id (AGREED §1.2 privileged access).
        """
        raw_rows = await self._transport.transport_view_inbox(
            str(hermes_id), state, limit, before_seq
        )
        return [InboxRow.model_validate(r) for r in raw_rows]

    async def dlq(
        self,
        sender_uuid: AgentId,
        *,
        limit: int = _DEFAULT_LIMIT,
    ) -> list[DlqRow]:
        """List DLQ entries via hermes://dlq/{sender_uuid} (AGREED §2)."""
        raw_rows = await self._transport.transport_dlq(str(sender_uuid), limit)
        return [DlqRow.model_validate(r) for r in raw_rows]
