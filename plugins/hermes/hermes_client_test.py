"""Tests for HermesBrokerClient — plugin-side of AGREED §8 integration tests.

Uses FakeHermesTransport; no Hermes server required.
"""
from __future__ import annotations

import pytest

from argus.errors import RejectError
from plugins.hermes.hermes_client import (
    FakeHermesTransport,
    HermesBrokerClient,
    LiveHermesTransport,
    ReadState,
    SendState,
)


@pytest.fixture
def transport() -> FakeHermesTransport:
    return FakeHermesTransport()


@pytest.fixture
def client(transport: FakeHermesTransport) -> HermesBrokerClient:
    return HermesBrokerClient(transport)


# ---------------------------------------------------------------------------
# Test 1 (AGREED §8 #1) — msg_id round-trip
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_msg_id_round_trip(
    client: HermesBrokerClient, transport: FakeHermesTransport
) -> None:
    """Transport-assigned msg_id flows through send→read→view_inbox→dlq verbatim.

    REVERT-PROVE: if the client synthesized a msg_id instead of echoing the
    transport's, transport_read() would raise RejectError(reason="message_not_found")
    because _FakeMsg rows are keyed by uuid4 values assigned in transport_send() —
    a client-synthesized id would not exist in the dict.
    Synthesis is structurally impossible: send() and read() contain no uuid-minting
    path; the `if not raw.get("msg_id")` guards ensure msg_id MUST come from the
    transport raw response.
    """
    sender = "pm-artemis"
    recipient = "tl-hermes-plugin"

    result = await client.send(sender, recipient, "hello from broker")
    msg_id = result.msg_id

    assert msg_id, "transport must return a non-empty msg_id"
    assert result.send_state == SendState.ack
    assert result.recipient_uuid == recipient

    # read() uses msg_id verbatim — echoes the same id
    read_result = await client.read(msg_id)
    assert read_result.msg_id == msg_id

    # view_inbox (state=read — after read()) shows the msg_id
    inbox = await client.view_inbox(recipient, state="read")
    assert any(row.msg_id == msg_id for row in inbox)

    # DLQ: inject entry with a known id; dlq() must echo it without synthesizing
    dlq_msg_id = "dlq-entry-x"
    transport.inject_dlq_entry(
        sender_uuid=sender,
        msg_id=dlq_msg_id,
        recipient_uuid=recipient,
        preview="failed send preview",
        seq=99,
        ts=1_000_000.0,
        send_attempts=3,
    )
    dlq_rows = await client.dlq(sender)
    assert len(dlq_rows) == 1
    assert dlq_rows[0].msg_id == dlq_msg_id


# ---------------------------------------------------------------------------
# Test 4 (AGREED §8 #4) — spoof / sender attribution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sender_attribution(
    client: HermesBrokerClient, transport: FakeHermesTransport
) -> None:
    """Broker sends with an explicit sender_uuid; stored row attributes that exact sender.

    The non-broker path does not exist in this client: send() has a single path that
    calls transport_send(sender_uuid, ...) with the caller-supplied value. Caller (P-W2)
    is responsible for providing sender_uuid from caller_ctx.agent_id — never from
    caller-supplied tool input — per the docstring on HermesBrokerClient.send().
    Hermes enforces connection-level privilege on top; this client is always the broker side.
    """
    sender = "pm-artemis"
    recipient = "tl-hermes-plugin"

    result = await client.send(sender, recipient, "attributed message")
    msg_id = result.msg_id

    # Stored row attributes the exact sender passed in
    stored = transport._messages[msg_id]
    assert stored.sender_uuid == sender

    # read() response also echoes the attributed sender
    read_result = await client.read(msg_id)
    assert read_result.sender_uuid == sender


# ---------------------------------------------------------------------------
# Test 8 (AGREED §8 #8) — read-state-neutral
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_view_inbox_read_state_neutral(
    client: HermesBrokerClient, transport: FakeHermesTransport
) -> None:
    """view_inbox() transitions nothing; only read() does (AGREED §1.2).

    After send, the message is unread. Multiple view_inbox() calls leave it unread
    (no mutation of the underlying _FakeMsg.read_state). Only read() transitions
    the store row to read, after which the message disappears from unread and
    appears in the read inbox.
    """
    sender = "pm-artemis"
    recipient = "tl-hermes-plugin"

    result = await client.send(sender, recipient, "unread message")
    msg_id = result.msg_id

    # Browsing inbox multiple times — store row stays unread
    for _ in range(3):
        inbox = await client.view_inbox(recipient, state="unread")
        assert any(row.msg_id == msg_id for row in inbox)
        assert transport._messages[msg_id].read_state == "unread", (
            "view_inbox must never mutate read_state"
        )

    # read() is the ONLY transition — flips unread→read in the store
    read_result = await client.read(msg_id)
    assert read_result.read_state == ReadState.read
    assert transport._messages[msg_id].read_state == "read"

    # No longer in unread inbox
    unread = await client.view_inbox(recipient, state="unread")
    assert not any(row.msg_id == msg_id for row in unread)

    # Appears in read inbox
    read_inbox = await client.view_inbox(recipient, state="read")
    assert any(row.msg_id == msg_id for row in read_inbox)


# ---------------------------------------------------------------------------
# LiveHermesTransport stub — LOUD RejectError, not silent pass
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_transport_raises_reject_error() -> None:
    """LiveHermesTransport raises RejectError(reason='hermes_transport_not_built') on every call.

    Track H not built yet — stub must be loud (never silently pass or return empty dict).
    """
    live = LiveHermesTransport()
    live_client = HermesBrokerClient(live)  # type: ignore[arg-type]

    with pytest.raises(RejectError) as exc_info:
        await live_client.send("pm-artemis", "tl-hermes-plugin", "test")
    err = exc_info.value
    assert err.reason == "hermes_transport_not_built"
    assert "Track H" in err.correction_hint
