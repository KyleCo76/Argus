"""§8 end-to-end integration tests — AGREED ship-gate (Phase 3-P W6 deliverable).

Exercises the COMPOSED real production path with FakeHermesTransport + in-memory sqlite
+ injected fakes.  Every revert-prove exercises the real composed code path so that
reintroducing the break ACTUALLY fails the assertion (CEO/H1 STANDARD).

Covers (per AGREED §8 + P-W6 brief):
  §8 #1  msg_id round-trip — full tool_shim→broker→transport→read stack
  §8 #2  single-status one-row — send→view_inbox(unread)→read_message→view_inbox(read)
  §8 #4  spoof / attribution end-to-end + F1 effective_sender delivery
  P-W3   scheduler→internal_send→broker (one-shot)
  P-W4   spawn→verify→register (verified=True) + failed-path self-clean
"""
from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

import plugins.hermes.tool_shim as shim
from artemis.errors import RejectError
from artemis.exec.session_safety import KillResult, LaunchResult, ReadinessCheck
from plugins.hermes.hermes_client import FakeHermesTransport, HermesBrokerClient
from plugins.hermes.internal_send import artemis_hermes_send_internal
from plugins.hermes.scheduler import dequeue_and_deliver, schedule_message
from plugins.hermes.tool_shim import LaunchSpec, _ResolverConns

# ---------------------------------------------------------------------------
# Stable test identities
# ---------------------------------------------------------------------------

_CALLER_ID = "pm-artemis"
_TARGET_ID = "tl-hermes-plugin"
_SENDER_ID = "sentinel"  # for scheduler / internal_send tests

_AGENT_ID = "tl-hermes-plugin"
_PANE = "argus:tl-hermes-plugin"
_SESSION_ID = "sess-int-abc"
_HERMES_ID = "hermes-tl-hermes-plugin"
_CORR_TOKEN = "bb" * 16  # 32-hex placeholder


# ---------------------------------------------------------------------------
# DB schema helpers
# ---------------------------------------------------------------------------


_RESOLVER_SCHEMA = """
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
    status              TEXT DEFAULT 'active',
    tmux_session_name   TEXT
);
CREATE TABLE scheduled_messages (
    schedule_id     TEXT PRIMARY KEY,
    sender          TEXT NOT NULL,
    recipient       TEXT NOT NULL,
    message         TEXT NOT NULL,
    fires_at_epoch  INTEGER NOT NULL,
    created_at      INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
);
"""


def _make_conns(
    *,
    register_target: bool = True,
    target_is_descendant: bool = True,
) -> _ResolverConns:
    """In-memory sqlite3 DB with all resolver tables + scheduled_messages."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(_RESOLVER_SCHEMA)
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


# ---------------------------------------------------------------------------
# Context helpers
# ---------------------------------------------------------------------------


@contextmanager
def _test_ctx(
    broker: HermesBrokerClient,
    conns: _ResolverConns,
    *,
    caller_id: str = _CALLER_ID,
    emit_capture: list[tuple[str, dict[str, Any]]] | None = None,
) -> Generator[None, None, None]:
    """Inject broker, conns, caller context, and optional emit capture."""
    from artemis.daemon.mcp_server import _caller_context_var, _CallerContext

    async def _emit(name: str, payload: dict[str, Any]) -> None:
        if emit_capture is not None:
            emit_capture.append((name, payload))

    old_broker = shim._broker_override
    old_conns = shim._resolver_conns_override
    old_emit = shim._emit_override

    shim._broker_override = broker
    shim._resolver_conns_override = conns
    if emit_capture is not None:
        shim._emit_override = _emit

    ctx = _CallerContext(agent_id=caller_id, role="pm", session_id="sess-int-test")
    tok = _caller_context_var.set(ctx)
    try:
        yield
    finally:
        _caller_context_var.reset(tok)
        shim._broker_override = old_broker
        shim._resolver_conns_override = old_conns
        shim._emit_override = old_emit


@contextmanager
def _spawn_ctx(
    *,
    primitives: Any,
    setup: Any,
    broker: HermesBrokerClient,
    conns: _ResolverConns,
) -> Generator[list[tuple[str, dict[str, Any]]], None, None]:
    """Inject all spawn seam overrides; yield captured events."""
    captured: list[tuple[str, dict[str, Any]]] = []

    async def _emit(name: str, payload: dict[str, Any]) -> None:
        captured.append((name, payload))

    old_primitives = shim._spawn_primitives_override
    old_setup = shim._spawn_setup_override
    old_emit = shim._emit_override
    old_conns = shim._resolver_conns_override
    old_broker = shim._broker_override

    shim._spawn_primitives_override = primitives
    shim._spawn_setup_override = setup
    shim._emit_override = _emit
    shim._resolver_conns_override = conns
    shim._broker_override = broker

    try:
        yield captured
    finally:
        shim._spawn_primitives_override = old_primitives
        shim._spawn_setup_override = old_setup
        shim._emit_override = old_emit
        shim._resolver_conns_override = old_conns
        shim._broker_override = old_broker


# ---------------------------------------------------------------------------
# Fake spawn helpers (reused from P-W4 patterns)
# ---------------------------------------------------------------------------


class _FakeSpawnPrimitives:
    def __init__(
        self,
        *,
        verified: bool,
        sigkill_result: KillResult | None = None,
    ) -> None:
        self.verify_calls: list[dict[str, Any]] = []
        self.sigkill_calls: list[dict[str, Any]] = []
        self._verified = verified
        self._sigkill = sigkill_result or KillResult(killed_pids=[9001], window_killed=True)

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult:
        self.verify_calls.append({"session_id": session_id, "pane": pane})
        return LaunchResult(
            verified=self._verified,
            reason=None if self._verified else "integration_test_failure",
            signal_seen="both" if self._verified else "none",
        )

    async def process_tree_sigkill(
        self, pane: str, *, session_id: str | None = None
    ) -> KillResult:
        self.sigkill_calls.append({"pane": pane, "session_id": session_id})
        return self._sigkill


class _FakeSpawnSetup:
    def __init__(self, spec: LaunchSpec) -> None:
        self._spec = spec

    async def issue_launch(self, agent_id: str, role: str, parent_id: str | None) -> LaunchSpec:
        await shim.get_broker().register(
            self._spec.session_id, self._spec.hermes_id, self._spec.correlation_token
        )
        return self._spec


def _make_launch_spec(workdir: Path) -> LaunchSpec:
    return LaunchSpec(
        session_id=_SESSION_ID,
        pane=_PANE,
        workdir=workdir,
        hermes_id=_HERMES_ID,
        correlation_token=_CORR_TOKEN,
    )


# ---------------------------------------------------------------------------
# §8 #1 — msg_id round-trip (end-to-end composed path)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_msg_id_round_trip() -> None:
    """§8 #1 — msg_id assigned by transport flows through the full stack unchanged.

    Composed path: tool_shim.send_message → broker.send → FakeTransport.transport_send
    (mints uuid4) → msg_id returned → tool_shim.read_message passes it verbatim to
    broker.read → FakeTransport.transport_read echoes it → read_result["msg_id"] == sent id.

    REVERT-PROVE: if any layer (broker.send, broker.read, tool_shim) synthesized a new
    msg_id rather than echoing the one from FakeTransport, the final assertion
    `read_result["msg_id"] == msg_id` would fail because FakeTransport._messages is keyed
    by the uuid4 minted in transport_send — a synthesized id would not match any stored row,
    causing FakeTransport.transport_read to raise RejectError("message_not_found").
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns):
        send_result = await shim.send_message(f"#{_TARGET_ID}", "hello integration")

    assert "msg_id" in send_result, f"send must return msg_id, got: {send_result}"
    msg_id = send_result["msg_id"]
    assert msg_id, "msg_id must be non-empty"

    with _test_ctx(broker, conns):
        read_result = await shim.read_message(msg_id)

    assert read_result["msg_id"] == msg_id, (
        "read_message must echo the exact msg_id returned by send_message"
    )
    assert read_result["read_state"] == "read"
    assert read_result["content"] == "hello integration"


# ---------------------------------------------------------------------------
# §8 #2 — single-status one-row (send→view→read→view)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_single_status_one_row() -> None:
    """§8 #2 — read_message is the ONLY unread→read transition; view_inbox is neutral.

    Composed path: send → broker.view_inbox(unread) [row is unread; view_inbox NEVER
    mutates] → tool_shim.read_message [flips unread→read in FakeTransport] →
    broker.view_inbox(unread) [0 rows] → broker.view_inbox(read) [1 row].

    REVERT-PROVE: if FakeHermesTransport.transport_view_inbox mutated read_state (violating
    AGREED §1.2 read-state-neutral), the first view_inbox(unread) call would flip the row
    to read, and the subsequent view_inbox(unread) assertion of 0 rows would pass for the
    WRONG reason — the row wouldn't be visible via read_message. If FakeTransport used TWO
    separate tables for read/unread (violating AGREED §1.4 single-status-one-row), then
    view_inbox(read) after broker.read would return 0 rows because the row was never moved
    to the "read table". Both breaks cause test failures.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns):
        send_result = await shim.send_message(f"#{_TARGET_ID}", "status-test payload")

    msg_id = send_result["msg_id"]

    # Before read: view_inbox(unread) must show 1 row; view_inbox is read-state-neutral
    unread_before = await broker.view_inbox(_TARGET_ID, state="unread")
    assert len(unread_before) == 1, "one unread row expected before read_message"
    assert unread_before[0].msg_id == msg_id
    assert unread_before[0].read_state.value == "unread"

    # read_message flips the row to read (single-status mutation in place)
    with _test_ctx(broker, conns):
        await shim.read_message(msg_id)

    # After read: unread view must show 0 rows
    unread_after = await broker.view_inbox(_TARGET_ID, state="unread")
    assert len(unread_after) == 0, "no unread rows after read_message"

    # The same row is now visible as read
    read_rows = await broker.view_inbox(_TARGET_ID, state="read")
    assert len(read_rows) == 1, "one read row expected after read_message"
    assert read_rows[0].msg_id == msg_id
    assert read_rows[0].read_state.value == "read"


# ---------------------------------------------------------------------------
# §8 #4 — spoof / attribution end-to-end + F1 effective_sender
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_attribution_sender_is_caller_ctx() -> None:
    """§8 #4 — stored sender_uuid == caller_ctx.agent_id regardless of any input field.

    Composed path: tool_shim.send_message reads caller_ctx.agent_id → broker.send
    called with that value → FakeTransport stores it as sender_uuid.

    REVERT-PROVE: if send_message accepted a caller-supplied sender parameter and used it
    to set sender_uuid, an adversarial caller could spoof any sender. No such parameter
    exists in the tool signature; this test verifies the stored row reflects caller_ctx,
    not any hypothetical input. If the attribution line `sender_uuid = caller_ctx.agent_id`
    were removed or defaulted to a constant, the assertion would fail.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns, caller_id=_CALLER_ID):
        await shim.send_message(f"#{_TARGET_ID}", "attribution test")

    stored = list(transport._messages.values())
    assert len(stored) == 1
    assert stored[0].sender_uuid == _CALLER_ID, (
        f"sender_uuid must be caller_ctx.agent_id={_CALLER_ID!r}, got {stored[0].sender_uuid!r}"
    )


@pytest.mark.asyncio
async def test_e2e_f1_authorized_effective_sender_delivered_as_effective(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F1 — authorized effective_sender → broker.send called with sender_uuid==effective_sender.

    Composed path: send_message with effective_sender != caller → ACL gate (monkeypatched
    to allowed=True) passes → sender_uuid updated to effective_sender (F1 wire) →
    broker.send(sender_uuid=effective_sender, ...) → FakeTransport stores effective_sender.

    REVERT-PROVE: without the F1 wire (`sender_uuid = effective_sender` after ACL gate),
    broker.send would be called with caller_ctx.agent_id (_CALLER_ID), and the stored
    sender_uuid would equal _CALLER_ID — not _EFFECTIVE_SENDER — causing the assertion
    `stored[0].sender_uuid == _EFFECTIVE_SENDER` to fail.
    """
    from artemis.permissions.rules import PermissionResult

    _EFFECTIVE_SENDER = "sentinel"

    # Monkeypatch evaluate to return allowed=True for this test only
    monkeypatch.setattr(
        shim,
        "evaluate",
        lambda _req: PermissionResult(allowed=True),
    )

    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns, caller_id=_CALLER_ID):
        result = await shim.send_message(
            f"#{_TARGET_ID}",
            "f1-effective-sender payload",
            effective_sender=_EFFECTIVE_SENDER,
        )

    assert "msg_id" in result, f"send must succeed, got: {result}"
    stored = list(transport._messages.values())
    assert len(stored) == 1
    assert stored[0].sender_uuid == _EFFECTIVE_SENDER, (
        f"F1: sender_uuid must be effective_sender={_EFFECTIVE_SENDER!r} after ACL gate, "
        f"got {stored[0].sender_uuid!r}"
    )


@pytest.mark.asyncio
async def test_e2e_denied_effective_sender_does_not_deliver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing deny path still passes — denied effective_sender returns error, no send.

    REVERT-PROVE: if the ACL gate were removed, the send would proceed and broker.send
    would be called — transport._messages would be non-empty, failing the assertion.
    """
    from artemis.permissions.rules import PermissionResult

    monkeypatch.setattr(
        shim,
        "evaluate",
        lambda _req: PermissionResult(allowed=False, sub_code=None),
    )

    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    with _test_ctx(broker, conns, caller_id=_CALLER_ID):
        result = await shim.send_message(
            f"#{_TARGET_ID}",
            "should not send",
            effective_sender="unauthorized-agent",
        )

    assert "error" in result, "denied effective_sender must return error dict"
    assert len(transport._messages) == 0, "broker.send must not be called on denial"


# ---------------------------------------------------------------------------
# P-W3 — scheduler→internal_send→broker (one-shot)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_scheduler_internal_send_one_shot() -> None:
    """scheduler→internal_send→broker: scheduled message delivered once; second dequeue = nothing.

    Composed path: schedule_message (persists pending row) → dequeue_and_deliver
    (fires_at <= now → calls artemis_hermes_send_internal bound to real broker+conns)
    → FakeTransport stores message with scheduled sender → row status='fired'.
    Second dequeue_and_deliver call: no pending rows → 0 deliveries.

    REVERT-PROVE: if dequeue_and_deliver did NOT mark the row as 'fired' after delivery,
    the second dequeue call would find the row still 'pending' and re-deliver it —
    delivered_second would be non-empty, failing the one-shot assertion. The test exercises
    the real SQL UPDATE path in dequeue_and_deliver; without it the row stays pending.
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript(_RESOLVER_SCHEMA)
    # Register the recipient in hermes_names so internal_send can resolve it
    conn.execute(
        "INSERT INTO hermes_names (name_lower, canonical_name, agent_id, registered_at)"
        " VALUES (?,?,?,?)",
        (_TARGET_ID, _TARGET_ID, _TARGET_ID, 1.0),
    )
    conn.execute(
        "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
        " VALUES (?,?,?)",
        (_TARGET_ID, _SENDER_ID, "active"),
    )
    conn.commit()

    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)

    # Bind the internal_send_fn with real broker + connections (composed path)
    async def _send_fn(recipient: str, content: str, *, sender: str) -> Any:
        return await artemis_hermes_send_internal(
            recipient,
            content,
            sender=sender,
            broker=broker,
            hermes_conn=conn,
            sessions_conn=conn,
        )

    past_epoch = 1_000_000  # safely in the past
    now_epoch = 1_700_000_000

    schedule_id = schedule_message(conn, _SENDER_ID, _TARGET_ID, "scheduled hello", past_epoch)

    # First dequeue: past-due row fires
    delivered_first = await dequeue_and_deliver(conn, now_epoch, _send_fn)
    assert schedule_id in delivered_first, "scheduled message must be delivered on first dequeue"
    assert len(transport._messages) == 1, "exactly one message must be in FakeTransport"

    stored = list(transport._messages.values())
    assert stored[0].sender_uuid == _SENDER_ID, "sender must be the scheduled sender"
    assert stored[0].recipient_uuid == _TARGET_ID
    assert stored[0].content == "scheduled hello"

    # Second dequeue (one-shot): row is now 'fired' — nothing to deliver
    delivered_second = await dequeue_and_deliver(conn, now_epoch, _send_fn)
    assert len(delivered_second) == 0, "second dequeue must deliver nothing (one-shot)"
    assert len(transport._messages) == 1, "no duplicate message in FakeTransport"


# ---------------------------------------------------------------------------
# P-W4 — spawn→verify→register (verified=True) + failed self-clean
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_e2e_spawn_verified_registers_and_emits_succeeded() -> None:
    """spawn verified=True → broker.register on FakeTransport + hermes.spawn.succeeded emitted.

    Composed path: tool_shim.spawn → FakeSpawnSetup.issue_launch → FakeSpawnPrimitives
    verify_launch(verified=True) → broker.register(session_id, hermes_id, token) → emit
    hermes.spawn.succeeded + argus.session.registered.

    REVERT-PROVE: if broker.register were not called on success, transport._registrations
    would be empty and the assertion `_SESSION_ID in transport._registrations` would fail.
    If hermes.spawn.succeeded were emitted without verified=True, the spawn success invariant
    (§4 AGREED) would be violated — this test locks that succeeded ONLY follows verified=True.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = _FakeSpawnPrimitives(verified=True)
    conns, _ = _make_conns_spawn()

    with tempfile.TemporaryDirectory() as td:
        spec = _make_launch_spec(Path(td) / "workdir")
        setup = _FakeSpawnSetup(spec)

        with _spawn_ctx(primitives=primitives, setup=setup, broker=broker, conns=conns) as events:
            result = await shim.spawn(_AGENT_ID, "worker", None)

    assert result["status"] == "ok"
    assert result["session_id"] == _SESSION_ID

    event_names = [e[0] for e in events]
    assert "hermes.spawn.requested" in event_names, (
        "hermes.spawn.requested must be emitted (R1 — authority-gate / firehose interposition)"
    )
    assert "hermes.spawn.succeeded" in event_names, "hermes.spawn.succeeded must be emitted"
    assert "argus.session.registered" in event_names
    assert "hermes.spawn.failed" not in event_names

    # broker.register called → registration recorded in FakeTransport
    assert _SESSION_ID in transport._registrations, "broker.register must be called on verified"
    stored_hermes_id, stored_token = transport._registrations[_SESSION_ID]
    assert stored_hermes_id == _HERMES_ID
    assert stored_token == _CORR_TOKEN


@pytest.mark.asyncio
async def test_e2e_spawn_failed_self_cleans_no_succeeded() -> None:
    """spawn verified=False → process_tree_sigkill called + hermes.spawn.succeeded NOT emitted.

    Composed path: tool_shim.spawn → verify_launch(verified=False) → emit spawn.failed +
    session.launch_failed → process_tree_sigkill (self-clean) → workdir removed →
    registry row deleted → raise RejectError.

    REVERT-PROVE: if process_tree_sigkill were not called on failure (no self-clean),
    primitives.sigkill_calls would be empty, failing the assertion. If hermes.spawn.succeeded
    were emitted regardless of verified, the assert-not-in check would fail — this locks the
    §4 invariant that succeeded ONLY follows verified=True.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = _FakeSpawnPrimitives(verified=False)
    conns, conn = _make_conns_spawn()
    conn.execute(
        "INSERT INTO claimed_sessions (claimed_by_agent_id, status) VALUES (?,?)",
        (_AGENT_ID, "active"),
    )
    conn.commit()

    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td) / "workdir"
        workdir.mkdir()
        spec = _make_launch_spec(workdir)
        setup = _FakeSpawnSetup(spec)

        with _spawn_ctx(primitives=primitives, setup=setup, broker=broker, conns=conns) as events:
            with pytest.raises(RejectError) as exc_info:
                await shim.spawn(_AGENT_ID, "worker", None)

    assert exc_info.value.reason == "spawn_verify_failed"

    event_names = [e[0] for e in events]
    assert "hermes.spawn.requested" in event_names, (
        "hermes.spawn.requested must be emitted even on the failed path (R1)"
    )
    assert "hermes.spawn.failed" in event_names
    assert "hermes.spawn.succeeded" not in event_names, (
        "hermes.spawn.succeeded must NOT be emitted on verified=False"
    )

    # Self-clean: sigkill must have been called
    assert len(primitives.sigkill_calls) == 1, "process_tree_sigkill must be called on failure"

    # broker.register IS called by issue_launch (H6-recipe) before verify_launch;
    # CC never connected so entry is orphaned but harmless (unique T per spawn).
    assert _SESSION_ID in transport._registrations


def _make_conns_spawn() -> tuple[_ResolverConns, sqlite3.Connection]:
    """Minimal spawn-test DB schema (claimed_sessions with tmux_session_name column)."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE hermes_names (
            name_lower TEXT NOT NULL, canonical_name TEXT NOT NULL,
            agent_id TEXT NOT NULL, registered_at REAL NOT NULL,
            deregistered_at REAL, PRIMARY KEY (name_lower, registered_at)
        );
        CREATE TABLE sessions (agent_id TEXT NOT NULL, is_primary INTEGER DEFAULT 0,
            role TEXT, status TEXT DEFAULT 'active');
        CREATE TABLE claimed_sessions (
            tmux_session_name TEXT PRIMARY KEY,
            claim_type TEXT NOT NULL DEFAULT 'auto',
            claimed_at INTEGER NOT NULL DEFAULT 0,
            released_at INTEGER,
            claimed_by_agent_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active'
        );
        """
    )
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None), conn
