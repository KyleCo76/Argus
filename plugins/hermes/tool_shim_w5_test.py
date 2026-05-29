"""P-W5 tests — 8 remaining tool stubs + manifest events + hermes.message.* emits.

All tests follow the CEO/H1 STANDARD: drive the real production code path via
injected fakes so that reverting to _STUB (or wrong name / skipped delegation)
ACTUALLY fails the assertion.

Covers:
  - ack_message → broker.read (fold, no distinct ack)
  - dlq_list → broker.dlq(caller_ctx.agent_id)
  - register_name / deregister_name → resolver round-trip
  - manifest: canonical published names, no stale V2 names
  - send_message: hermes.message.requested + .succeeded emits (exact canonical names)
"""
from __future__ import annotations

import sqlite3
import tomllib
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

import plugins.hermes.tool_shim as shim
from artemis.errors import RejectError
from plugins.hermes.hermes_client import FakeHermesTransport, HermesBrokerClient
from plugins.hermes.tool_shim import _ResolverConns

# ---------------------------------------------------------------------------
# Stable test identities
# ---------------------------------------------------------------------------

_CALLER_ID = "pm-artemis"
_TARGET_ID = "tl-hermes-plugin"


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------


def _make_conns(
    *, register_target: bool = True, target_is_descendant: bool = True
) -> _ResolverConns:
    """In-memory sqlite3 with resolver schema (hermes_names + sessions + claimed_sessions)."""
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
        conn.execute(
            "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
            " VALUES (?,?,?)",
            (_TARGET_ID, _CALLER_ID, "active"),
        )
    conn.commit()
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


def _make_name_only_conns() -> _ResolverConns:
    """Minimal in-memory DB for register_name/deregister_name tests only."""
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
    conn.commit()
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


# ---------------------------------------------------------------------------
# Context managers — inject overrides
# ---------------------------------------------------------------------------


@contextmanager
def _broker_ctx(
    broker: HermesBrokerClient,
    conns: _ResolverConns,
    caller_id: str = _CALLER_ID,
) -> Generator[list[tuple[str, dict[str, Any]]], None, None]:
    """Inject broker + conns + caller context + emit capture."""
    from artemis.daemon.mcp_server import _caller_context_var, _CallerContext

    captured: list[tuple[str, dict[str, Any]]] = []

    async def _emit(name: str, payload: dict[str, Any]) -> None:
        captured.append((name, payload))

    old_broker = shim._broker_override
    old_conns = shim._resolver_conns_override
    old_emit = shim._emit_override
    shim._broker_override = broker
    shim._resolver_conns_override = conns
    shim._emit_override = _emit

    ctx = _CallerContext(agent_id=caller_id, role="pm", session_id="sess-test")
    tok = _caller_context_var.set(ctx)
    try:
        yield captured
    finally:
        _caller_context_var.reset(tok)
        shim._broker_override = old_broker
        shim._resolver_conns_override = old_conns
        shim._emit_override = old_emit


@contextmanager
def _conns_ctx(conns: _ResolverConns, caller_id: str = _CALLER_ID) -> Generator[None, None, None]:
    """Inject resolver conns + caller context only (no broker override)."""
    from artemis.daemon.mcp_server import _caller_context_var, _CallerContext

    old_conns = shim._resolver_conns_override
    shim._resolver_conns_override = conns

    ctx = _CallerContext(agent_id=caller_id, role="pm", session_id="sess-test")
    tok = _caller_context_var.set(ctx)
    try:
        yield
    finally:
        _caller_context_var.reset(tok)
        shim._resolver_conns_override = old_conns


# ---------------------------------------------------------------------------
# ack_message → broker.read (FOLD: no distinct ack in V3)
# REVERT-PROVE: reverting ack_message to _STUB → does NOT call broker.read →
#   FakeHermesTransport._messages unchanged (msg still unread) → read_state check fails.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ack_message_delegates_to_broker_read() -> None:
    """ack_message folds to broker.read; reverting to _STUB makes the read_state assert fail."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    # Pre-populate a message via broker.send so transport has the msg_id
    with _broker_ctx(broker, conns) as _:
        send_result = await shim.send_message(f"#{_TARGET_ID}", "ack test payload")

    msg_id = send_result["msg_id"]

    # Verify message is initially unread
    assert transport._messages[msg_id].read_state == "unread"

    # ack_message should fold to broker.read — mutating read_state to "read"
    with _broker_ctx(broker, conns) as _:
        ack_result = await shim.ack_message(msg_id)

    assert ack_result["msg_id"] == msg_id
    assert ack_result["read_state"] == "read", (
        "ack_message must fold to broker.read (the ONLY unread→read transition)"
    )
    # Real path: transport._messages row was mutated by broker.read
    assert transport._messages[msg_id].read_state == "read", (
        "reverting ack_message to _STUB would leave read_state=='unread' here"
    )


@pytest.mark.asyncio
async def test_ack_message_emits_message_read() -> None:
    """ack_message emits hermes.message.read (canonical name — §2.3)."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _broker_ctx(broker, conns) as _:
        send_result = await shim.send_message(f"#{_TARGET_ID}", "payload")
    msg_id = send_result["msg_id"]

    with _broker_ctx(broker, conns) as ack_events:
        await shim.ack_message(msg_id)

    emitted_names = [e[0] for e in ack_events]
    assert "hermes.message.read" in emitted_names, (
        f"hermes.message.read must be emitted; got {emitted_names}"
    )


# ---------------------------------------------------------------------------
# dlq_list → broker.dlq(caller_ctx.agent_id)
# REVERT-PROVE: reverting dlq_list to _STUB → broker.dlq never called → entries empty
#   even though transport has injected DLQ entries for the caller.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dlq_list_delegates_with_caller_agent_id() -> None:
    """dlq_list calls broker.dlq with caller_ctx.agent_id.

    Revert-prove: using a hardcoded/other sender_uuid returns nothing (no entries match).
    """
    transport = FakeHermesTransport()

    # Inject DLQ entries keyed by _CALLER_ID (the caller's sender_uuid)
    transport.inject_dlq_entry(
        sender_uuid=_CALLER_ID,
        msg_id="dlq-msg-001",
        recipient_uuid="some-agent",
        preview="failed delivery 1",
        seq=1,
        ts=1000.0,
        send_attempts=3,
    )
    transport.inject_dlq_entry(
        sender_uuid=_CALLER_ID,
        msg_id="dlq-msg-002",
        recipient_uuid="another-agent",
        preview="failed delivery 2",
        seq=2,
        ts=2000.0,
        send_attempts=5,
    )
    # Inject an entry for a DIFFERENT sender — must NOT appear in results
    transport.inject_dlq_entry(
        sender_uuid="other-agent",
        msg_id="dlq-msg-999",
        recipient_uuid="someone",
        preview="not caller's",
        seq=9,
        ts=9000.0,
    )

    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _broker_ctx(broker, conns, caller_id=_CALLER_ID) as _:
        result = await shim.dlq_list(limit=50)

    assert isinstance(result, list), "dlq_list must return a list"
    msg_ids = [e["msg_id"] for e in result]
    assert "dlq-msg-001" in msg_ids, "caller's DLQ entry must be in results"
    assert "dlq-msg-002" in msg_ids, "caller's DLQ entry must be in results"
    assert "dlq-msg-999" not in msg_ids, (
        "other sender's DLQ entry must NOT be in results — "
        "reverting to hardcoded sender_uuid would break this"
    )


# ---------------------------------------------------------------------------
# register_name / deregister_name → resolver round-trip on in-memory sqlite
# REVERT-PROVE: reverting register_name to _STUB → resolve_name after register returns None.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_register_name_round_trip() -> None:
    """register_name → real resolver; resolve_name after register returns the agent_id."""
    from artemis.plugin.hermes_name_resolver import resolve_name

    conns = _make_name_only_conns()

    with _conns_ctx(conns):
        result = await shim.register_name("my-agent", "pm-artemis")

    assert result.get("ok") is True, f"register_name must succeed; got {result}"
    # Verify via resolver: real path mutated hermes_names table
    resolved = resolve_name(conns.hermes_conn, "my-agent")
    assert resolved == "pm-artemis", (
        "reverting register_name to _STUB would leave hermes_names unchanged → resolve_name=None"
    )


@pytest.mark.asyncio
async def test_deregister_name_removes_binding() -> None:
    """deregister_name soft-deletes the binding; resolve_name returns None after deregister."""
    from artemis.plugin.hermes_name_resolver import resolve_name

    conns = _make_name_only_conns()

    with _conns_ctx(conns):
        await shim.register_name("temp-agent", "tl-hermes-plugin")

    # Verify it's registered
    assert resolve_name(conns.hermes_conn, "temp-agent") == "tl-hermes-plugin"

    with _conns_ctx(conns):
        result = await shim.deregister_name("temp-agent")

    assert result.get("ok") is True, f"deregister_name must succeed; got {result}"
    # Real path: hermes_names row soft-deleted (deregistered_at set)
    resolved_after = resolve_name(conns.hermes_conn, "temp-agent")
    assert resolved_after is None, (
        "reverting deregister_name to _STUB would leave binding active → resolve_name != None"
    )


# ---------------------------------------------------------------------------
# Manifest: canonical published names + NO stale V2 names
# REVERT-PROVE: re-introducing a V2 name (hermes.message_sent) fails the stale-name check.
# ---------------------------------------------------------------------------

_STALE_V2_NAMES = {
    "hermes.message_sent",
    "hermes.message_read",
    "hermes.agent_registered",
    "hermes.agent_unregistered",
}

_CANONICAL_PUBLISHED = [
    "hermes.message.requested",
    "hermes.message.read",
    "hermes.spawn.requested",
    "hermes.kill.requested",
]


def test_manifest_published_events_are_canonical() -> None:
    """artemis-plugin.toml published list matches canonical table §3 item 3 exactly."""
    toml_path = Path(__file__).parent / "artemis-plugin.toml"
    with toml_path.open("rb") as f:
        manifest = tomllib.load(f)

    events_cap = next(
        (c for c in manifest["capabilities"] if c["type"] == "events"), None
    )
    assert events_cap is not None, "manifest must have a capabilities entry with type='events'"

    published = events_cap["details"]["published"]
    assert set(published) == set(_CANONICAL_PUBLISHED), (
        f"published list must match canonical names exactly.\n"
        f"  Got:      {sorted(published)}\n"
        f"  Expected: {sorted(_CANONICAL_PUBLISHED)}"
    )


def test_manifest_no_stale_v2_event_names() -> None:
    """No stale V2 event names in artemis-plugin.toml.

    REVERT-PROVE: re-introducing 'hermes.message_sent' into published would
    appear in the set intersection below and fail this assertion.
    """
    toml_path = Path(__file__).parent / "artemis-plugin.toml"
    with toml_path.open("rb") as f:
        manifest = tomllib.load(f)

    events_cap = next(c for c in manifest["capabilities"] if c["type"] == "events")
    published = set(events_cap["details"]["published"])
    subscribed = set(events_cap["details"].get("subscribed", []))
    all_names = published | subscribed

    stale_present = all_names & _STALE_V2_NAMES
    assert not stale_present, (
        f"Stale V2 event names found in manifest: {stale_present!r}. "
        f"Revert-prove: adding 'hermes.message_sent' would surface here."
    )


# ---------------------------------------------------------------------------
# hermes.message.* emit call-sites in send_message
# REVERT-PROVE: removing the emit call → the captured list lacks the name → assertion fails.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_message_emits_requested_and_succeeded() -> None:
    """send_message emits hermes.message.requested (before broker.send) + .succeeded (on ack).

    REVERT-PROVE: removing either emit call from send_message leaves the captured list
    without that event name, failing the assertion.
    Canonical name check: exact string comparison (not prefix/substring).
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _broker_ctx(broker, conns) as events:
        await shim.send_message(f"#{_TARGET_ID}", "emit test payload")

    emitted_names = [e[0] for e in events]
    assert "hermes.message.requested" in emitted_names, (
        f"hermes.message.requested must be emitted before broker.send; got {emitted_names}"
    )
    assert "hermes.message.succeeded" in emitted_names, (
        f"hermes.message.succeeded must be emitted on ack; got {emitted_names}"
    )
    # Exact canonical names — no stale V2 / truncated names allowed
    assert "hermes.message_sent" not in emitted_names, "stale V2 name must not be emitted"
    assert "hermes.message.requested" in emitted_names  # re-assert exact string


@pytest.mark.asyncio
async def test_send_message_emits_rejected_on_unresolvable_target() -> None:
    """send_message emits hermes.message.rejected when resolve_address raises RejectError."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns(register_target=False, target_is_descendant=False)

    with _broker_ctx(broker, conns) as events:
        with pytest.raises(RejectError) as exc_info:
            await shim.send_message("#totally-unknown", "should fail")

    assert exc_info.value.reason == "name_not_found"
    emitted_names = [e[0] for e in events]
    assert "hermes.message.rejected" in emitted_names, (
        f"hermes.message.rejected must be emitted on routing failure; got {emitted_names}"
    )
    assert "hermes.message.requested" not in emitted_names, (
        "hermes.message.requested must NOT be emitted when routing fails (emitted after resolve)"
    )


@pytest.mark.asyncio
async def test_read_message_emits_message_read() -> None:
    """read_message emits hermes.message.read with canonical name."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _broker_ctx(broker, conns) as _:
        send_result = await shim.send_message(f"#{_TARGET_ID}", "read-emit test")
    msg_id = send_result["msg_id"]

    with _broker_ctx(broker, conns) as read_events:
        await shim.read_message(msg_id)

    emitted_names = [e[0] for e in read_events]
    assert "hermes.message.read" in emitted_names, (
        f"hermes.message.read must be emitted by read_message; got {emitted_names}"
    )
    assert "hermes.message_read" not in emitted_names, "stale V2 name must not be emitted"
