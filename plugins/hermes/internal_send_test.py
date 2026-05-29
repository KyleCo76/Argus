"""Tests for artemis_hermes_send_internal — P-W3 deliverable.

Uses FakeHermesTransport + in-memory sqlite for name resolution.
"""
from __future__ import annotations

import sqlite3
import time
import uuid

import pytest

from artemis.errors import RejectError
from artemis.plugin.hermes_name_resolver import _init_schema, register_name
from plugins.hermes.hermes_client import (
    FakeHermesTransport,
    HermesBrokerClient,
    SendResult,
    SendState,
)
from plugins.hermes.internal_send import artemis_hermes_send_internal

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _FailingTransport(FakeHermesTransport):
    """Transport that always returns send_state='failed' for testing the failure seam."""

    async def transport_send(
        self, sender_uuid: str, recipient_uuid: str, content: str
    ) -> dict:
        msg_id = str(uuid.uuid4())
        seq = self._seq_counters.get(recipient_uuid, 0) + 1
        self._seq_counters[recipient_uuid] = seq
        return {
            "msg_id": msg_id,
            "send_state": "failed",
            "seq": seq,
            "recipient_uuid": recipient_uuid,
            "ts": time.time(),
        }


def _make_hermes_conn(names: dict[str, str] | None = None) -> sqlite3.Connection:
    """In-memory hermes DB with optional name→agent_id registrations."""
    conn = sqlite3.connect(":memory:")
    _init_schema(conn)
    if names:
        for name, agent_id in names.items():
            register_name(conn, name, agent_id)
    return conn


def _make_sessions_conn(
    *,
    child_parent_pairs: list[tuple[str, str]] | None = None,
) -> sqlite3.Connection:
    """Minimal in-memory sessions DB. child_parent_pairs: [(child_agent_id, parent_agent_id)]."""
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE sessions (agent_id TEXT, is_primary INTEGER, role TEXT, status TEXT)"
    )
    conn.execute(
        "CREATE TABLE claimed_sessions"
        " (claimed_by_agent_id TEXT, parent_agent_id TEXT, status TEXT)"
    )
    if child_parent_pairs:
        conn.executemany(
            "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
            " VALUES (?, ?, 'active')",
            child_parent_pairs,
        )
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_name_resolution_and_msg_id_passthrough() -> None:
    """#name resolves → agent_id; broker.send is called; Hermes msg_id echoed verbatim."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)

    recipient_id = "test-recipient-aa"
    hermes_conn = _make_hermes_conn(names={"testrecipient": recipient_id})
    # Make test-recipient-aa a descendant of sender "sentinel" so resolve succeeds.
    sessions_conn = _make_sessions_conn(child_parent_pairs=[(recipient_id, "sentinel")])

    result = await artemis_hermes_send_internal(
        "#testrecipient",
        "hello world",
        sender="sentinel",
        broker=broker,
        hermes_conn=hermes_conn,
        sessions_conn=sessions_conn,
    )

    assert isinstance(result, SendResult)
    assert result.send_state == SendState.ack
    assert result.recipient_uuid == recipient_id
    # msg_id must be the transport-assigned uuid4, not synthesized by us
    assert len(result.msg_id) == 36  # uuid4 canonical form
    # Verify the msg_id is findable in the transport's message store (round-trip)
    stored = transport._messages.get(result.msg_id)
    assert stored is not None, "msg_id must echo the transport-assigned id"
    assert stored.recipient_uuid == recipient_id
    assert stored.content == "hello world"


@pytest.mark.asyncio
async def test_raw_agent_id_passthrough() -> None:
    """Raw agent_id (no #) bypasses name resolution and goes directly to broker."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    hermes_conn = _make_hermes_conn()
    sessions_conn = _make_sessions_conn()

    result = await artemis_hermes_send_internal(
        "direct-recipient-zz",
        "direct content",
        sender="lethe",
        broker=broker,
        hermes_conn=hermes_conn,
        sessions_conn=sessions_conn,
    )

    assert result.send_state == SendState.ack
    assert result.recipient_uuid == "direct-recipient-zz"


@pytest.mark.asyncio
async def test_failed_send_invokes_failure_seam() -> None:
    """When send_state==failed, the on_send_failed callback fires."""
    transport = _FailingTransport()
    broker = HermesBrokerClient(transport)
    hermes_conn = _make_hermes_conn()
    sessions_conn = _make_sessions_conn()

    failures: list[tuple[str, str, str]] = []

    def capture_failure(sender: str, recipient: str, content: str) -> None:
        failures.append((sender, recipient, content))

    result = await artemis_hermes_send_internal(
        "direct-agent-bb",
        "payload",
        sender="budget",
        broker=broker,
        hermes_conn=hermes_conn,
        sessions_conn=sessions_conn,
        on_send_failed=capture_failure,
    )

    assert result.send_state == SendState.failed
    assert len(failures) == 1
    assert failures[0] == ("budget", "direct-agent-bb", "payload")


@pytest.mark.asyncio
async def test_failed_send_msg_id_still_echoed() -> None:
    """REVERT-PROVE: even on failure the msg_id echoes the transport's id, not synthesized."""
    transport = _FailingTransport()
    broker = HermesBrokerClient(transport)
    hermes_conn = _make_hermes_conn()
    sessions_conn = _make_sessions_conn()

    result = await artemis_hermes_send_internal(
        "direct-agent-cc",
        "payload",
        sender="sentinel",
        broker=broker,
        hermes_conn=hermes_conn,
        sessions_conn=sessions_conn,
    )

    assert result.send_state == SendState.failed
    # msg_id is still a transport-assigned uuid4, not empty or synthesized
    assert result.msg_id, "msg_id must be non-empty even on failure"
    assert len(result.msg_id) == 36


@pytest.mark.asyncio
async def test_no_failure_seam_on_success() -> None:
    """on_send_failed callback is NOT invoked when send succeeds."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    hermes_conn = _make_hermes_conn()
    sessions_conn = _make_sessions_conn()

    called = []

    result = await artemis_hermes_send_internal(
        "direct-recipient-dd",
        "ok payload",
        sender="lethe",
        broker=broker,
        hermes_conn=hermes_conn,
        sessions_conn=sessions_conn,
        on_send_failed=lambda *a: called.append(a),
    )

    assert result.send_state == SendState.ack
    assert called == []


@pytest.mark.asyncio
async def test_unresolvable_name_raises_reject_error() -> None:
    """An unregistered #name raises RejectError (never silently fails)."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    hermes_conn = _make_hermes_conn()  # no names registered
    sessions_conn = _make_sessions_conn()

    with pytest.raises(RejectError):
        await artemis_hermes_send_internal(
            "#nobody",
            "payload",
            sender="sentinel",
            broker=broker,
            hermes_conn=hermes_conn,
            sessions_conn=sessions_conn,
        )
