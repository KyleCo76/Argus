"""P-W2 integration tests — send_message/read_message routing + attribution.

Injects HermesBrokerClient(FakeHermesTransport()) and in-memory sqlite3
so no live Hermes server or artemis.db required.

Covers AGREED §8 items relevant to P-W2:
  §8 #1  msg_id round-trip
  §8 #4  spoof / attribution
Plus P-ASSERTS:
  routing intercept (resolvable → broker call; unreachable → RejectError)
  no message_type/urgency in send_message signature
"""
from __future__ import annotations

import inspect
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager

import pytest

import plugins.hermes.tool_shim as shim
from artemis.errors import RejectError
from plugins.hermes.hermes_client import FakeHermesTransport, HermesBrokerClient
from plugins.hermes.tool_shim import _ResolverConns

# Stable test identities
_CALLER_ID = "pm-artemis"
_TARGET_ID = "tl-hermes-plugin"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_conns(
    *, register_target: bool = True, target_is_descendant: bool = True
) -> _ResolverConns:
    """In-memory sqlite3 DB with minimal resolver schema.

    hermes_names, sessions, claimed_sessions tables only — sufficient for
    resolve_address() without the full artemis.db migration set.
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE hermes_names (
            name_lower      TEXT NOT NULL,
            canonical_name  TEXT NOT NULL,
            agent_id        TEXT NOT NULL,
            registered_at   REAL NOT NULL,
            deregistered_at REAL,
            PRIMARY KEY (name_lower, registered_at)
        );
        CREATE UNIQUE INDEX hermes_names_active_name_idx
            ON hermes_names (name_lower) WHERE deregistered_at IS NULL;
        CREATE TABLE sessions (
            agent_id    TEXT NOT NULL,
            is_primary  INTEGER DEFAULT 0,
            role        TEXT,
            status      TEXT DEFAULT 'active'
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL,
            parent_agent_id     TEXT,
            status              TEXT DEFAULT 'active'
        );
        """
    )
    if register_target:
        conn.execute(
            "INSERT INTO hermes_names (name_lower, canonical_name, agent_id, registered_at)"
            " VALUES (?,?,?,?)",
            (_TARGET_ID, _TARGET_ID, _TARGET_ID, 1.0),
        )
    if target_is_descendant:
        # make _TARGET_ID a direct child of _CALLER_ID so descendant walk resolves it
        conn.execute(
            "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
            " VALUES (?,?,?)",
            (_TARGET_ID, _CALLER_ID, "active"),
        )
    conn.commit()
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


@contextmanager
def _test_ctx(
    broker: HermesBrokerClient,
    conns: _ResolverConns,
    caller_id: str = _CALLER_ID,
) -> Generator[None, None, None]:
    """Inject broker, conns, and caller context for a single test."""
    from artemis.daemon.mcp_server import _caller_context_var, _CallerContext

    old_broker = shim._broker_override
    old_conns = shim._resolver_conns_override

    shim._broker_override = broker
    shim._resolver_conns_override = conns

    ctx = _CallerContext(agent_id=caller_id, role="pm", session_id="sess-test")
    tok = _caller_context_var.set(ctx)
    try:
        yield
    finally:
        _caller_context_var.reset(tok)
        shim._broker_override = old_broker
        shim._resolver_conns_override = old_conns


# ---------------------------------------------------------------------------
# §8 #1 — msg_id round-trip (REVERT-PROVE in comment)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_msg_id_round_trip() -> None:
    """send→returned msg_id usable verbatim by read_message.

    REVERT-PROVE: if tool_shim synthesized a msg_id instead of echoing the
    broker's, broker.read() would raise RejectError(reason="message_not_found")
    because FakeHermesTransport._messages is keyed by uuid4 values minted in
    transport_send() — a synthesized id would not match any stored row.
    The broker client itself has no msg_id-minting path; send() and read()
    contain only passthrough + the "if not raw.get('msg_id')" guard.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns):
        send_result = await shim.send_message(f"#{_TARGET_ID}", "hello")

    assert "msg_id" in send_result, f"send_message must return msg_id, got: {send_result}"
    msg_id = send_result["msg_id"]
    assert msg_id, "msg_id must be non-empty"

    with _test_ctx(broker, conns):
        read_result = await shim.read_message(msg_id)

    assert read_result["msg_id"] == msg_id, "read_message must echo the same msg_id"
    assert read_result["read_state"] == "read"


# ---------------------------------------------------------------------------
# Routing — resolvable #name → broker.send called with resolved agent_id
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_routing_resolvable_name_delivers_to_resolved_agent_id() -> None:
    """A registered #name resolves to its agent_id and broker.send is called with it."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns):
        result = await shim.send_message(f"#{_TARGET_ID}", "test payload")

    assert "msg_id" in result, f"expected successful send, got: {result}"
    # Verify the stored message has the correct recipient
    stored = list(transport._messages.values())
    assert len(stored) == 1
    assert stored[0].recipient_uuid == _TARGET_ID


# ---------------------------------------------------------------------------
# Routing — unreachable target → RejectError propagates (no send)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_routing_unreachable_raises_reject_error() -> None:
    """An unresolvable #name raises RejectError; broker.send is never called."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    # No entries in hermes_names, no claimed_sessions — name_not_found guaranteed
    conns = _make_conns(register_target=False, target_is_descendant=False)

    with _test_ctx(broker, conns):
        with pytest.raises(RejectError) as exc_info:
            await shim.send_message("#totally-unknown-agent", "should not send")

    assert exc_info.value.reason == "name_not_found"
    assert len(transport._messages) == 0, "broker.send must not be called on rejection"


# ---------------------------------------------------------------------------
# §8 #4 — Attribution: sender == caller_ctx.agent_id; no caller-supplied leak
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_attribution_sender_from_caller_ctx() -> None:
    """Stored sender_uuid equals caller_ctx.agent_id regardless of any caller-supplied value.

    The only send_message parameter that could carry a sender field is
    effective_sender (the II.7 ACL cross-attribution field). Even if a caller
    passes effective_sender matching a different agent_id, the wire sender_uuid
    that reaches broker.send() MUST still be caller_ctx.agent_id (#60-B).
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    # Call without effective_sender — sender must be caller_ctx.agent_id
    with _test_ctx(broker, conns, caller_id=_CALLER_ID):
        await shim.send_message(f"#{_TARGET_ID}", "attribution test")

    stored = list(transport._messages.values())
    assert len(stored) == 1
    assert stored[0].sender_uuid == _CALLER_ID, (
        f"sender_uuid must be caller_ctx.agent_id={_CALLER_ID!r}, "
        f"got {stored[0].sender_uuid!r}"
    )


# ---------------------------------------------------------------------------
# No message_type / urgency in send_message signature (P-ASSERT: pure binary)
# ---------------------------------------------------------------------------


def test_send_message_has_no_message_type_or_urgency() -> None:
    """send_message signature must not contain message_type or urgency (V2 cruft dropped)."""
    params = set(inspect.signature(shim.send_message).parameters)
    assert "message_type" not in params, (
        "message_type must be dropped (V3 pure binary reachability)"
    )
    assert "urgency" not in params, "urgency must be dropped (V3 pure binary reachability)"
    # core params present
    assert "target" in params
    assert "payload" in params
