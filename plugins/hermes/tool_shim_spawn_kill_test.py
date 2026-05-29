"""P-W4 tests — kill_agent (→ SIGKILL) + spawn (→ verify_launch).

Injects FakeSpawnPrimitives, FakeSpawnSetup, emit-capture, and in-memory
sqlite3 so no live Hermes server, tmux session, or artemis.db required.

Bakes §4 / §5 invariants:
  PA-1   kill_agent routes to process_tree_sigkill, NEVER a bare op; no orphan PID
  §4     spawn: .succeeded ONLY after verified=True
  §5     spawn failure: LOUD + self-clean (sigkill + workdir + registry row), no zombie
  LOUD   default SpawnPrimitives raises RejectError(reason=phase6_primitives_not_built)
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
from plugins.hermes.tool_shim import (
    LaunchSpec,
    _ResolverConns,
)

# ---------------------------------------------------------------------------
# Stable test identities
# ---------------------------------------------------------------------------

_AGENT_ID = "tl-hermes-plugin"
_PANE = "argus:tl-hermes-plugin"
_SESSION_ID = "sess-abc123"
_HERMES_ID = "hermes-tl-hermes-plugin"
_CORR_TOKEN = "aa" * 16  # 32-hex placeholder


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeSpawnPrimitives:
    """Injectable fake for SpawnPrimitives (verify_launch + process_tree_sigkill)."""

    def __init__(
        self,
        *,
        verify_result: LaunchResult | BaseException,
        sigkill_result: KillResult | BaseException | None = None,
    ) -> None:
        self.verify_calls: list[dict[str, Any]] = []
        self.sigkill_calls: list[dict[str, Any]] = []
        self._verify_result = verify_result
        self._sigkill_result = sigkill_result or KillResult(
            killed_pids=[9001], window_killed=True
        )

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult:
        self.verify_calls.append(
            {"session_id": session_id, "pane": pane, "workdir": workdir, "readiness": readiness}
        )
        if isinstance(self._verify_result, BaseException):
            raise self._verify_result
        return self._verify_result  # type: ignore[return-value]

    async def process_tree_sigkill(
        self, pane: str, *, session_id: str | None = None
    ) -> KillResult:
        self.sigkill_calls.append({"pane": pane, "session_id": session_id})
        if isinstance(self._sigkill_result, BaseException):
            raise self._sigkill_result
        return self._sigkill_result  # type: ignore[return-value]


class FakeSpawnSetup:
    """Injectable fake for SpawnSetup (issue_launch → LaunchSpec).
    Mirrors _LiveSpawnSetup: calls broker.register before returning (H6-recipe ordering).
    """

    def __init__(self, spec: LaunchSpec) -> None:
        self._spec = spec

    async def issue_launch(
        self,
        agent_id: str,
        role: str,
        parent_id: str | None,
    ) -> LaunchSpec:
        await shim.get_broker().register(
            self._spec.session_id, self._spec.hermes_id, self._spec.correlation_token
        )
        return self._spec


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------


def _make_conns(*, with_agent_row: bool = False) -> tuple[_ResolverConns, sqlite3.Connection]:
    """In-memory DB with minimal schema for spawn/kill tests."""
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
        CREATE TABLE sessions (
            agent_id   TEXT NOT NULL,
            is_primary INTEGER DEFAULT 0,
            role       TEXT,
            status     TEXT DEFAULT 'active'
        );
        CREATE TABLE claimed_sessions (
            tmux_session_name   TEXT PRIMARY KEY,
            claim_type          TEXT NOT NULL DEFAULT 'auto',
            claimed_at          INTEGER NOT NULL DEFAULT 0,
            released_at         INTEGER,
            claimed_by_agent_id TEXT NOT NULL,
            status              TEXT NOT NULL DEFAULT 'active'
        );
        """
    )
    if with_agent_row:
        conn.execute(
            "INSERT INTO claimed_sessions"
            " (tmux_session_name, claimed_by_agent_id, status)"
            " VALUES (?, ?, ?)",
            (_PANE, _AGENT_ID, "active"),
        )
        conn.commit()
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None), conn


# ---------------------------------------------------------------------------
# Context manager — inject all P-W4 overrides + emit capture
# ---------------------------------------------------------------------------


@contextmanager
def _spawn_kill_ctx(
    *,
    primitives: FakeSpawnPrimitives,
    setup: FakeSpawnSetup | None = None,
    conns: _ResolverConns | None = None,
    broker: HermesBrokerClient | None = None,
) -> Generator[list[tuple[str, dict[str, Any]]], None, None]:
    """Inject P-W4 seam overrides; yield captured events list."""
    captured: list[tuple[str, dict[str, Any]]] = []

    async def _emit(name: str, payload: dict[str, Any]) -> None:
        captured.append((name, payload))

    old_primitives = shim._spawn_primitives_override
    old_setup = shim._spawn_setup_override
    old_emit = shim._emit_override
    old_conns = shim._resolver_conns_override
    old_broker = shim._broker_override

    shim._spawn_primitives_override = primitives
    if setup is not None:
        shim._spawn_setup_override = setup
    shim._emit_override = _emit
    if conns is not None:
        shim._resolver_conns_override = conns
    if broker is not None:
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
# kill_agent tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_kill_routes_to_sigkill_not_bare_op() -> None:
    """PA-1 REVERT-PROVE: kill_agent invokes process_tree_sigkill, not a bare socket op.

    REVERT-PROVE: if kill_agent routed to a bare admin-socket op that returned ok
    while PIDs lived (V2 defect), primitives.sigkill_calls would be empty and this
    test would fail.  The ONLY path that populates sigkill_calls is process_tree_sigkill.
    """
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
        sigkill_result=KillResult(killed_pids=[1234, 5678], window_killed=True),
    )
    conns, _ = _make_conns(with_agent_row=True)

    with _spawn_kill_ctx(primitives=primitives, conns=conns) as events:
        result = await shim.kill_agent(_AGENT_ID)

    # Verify process_tree_sigkill was called (not a bare op)
    assert len(primitives.sigkill_calls) == 1, "process_tree_sigkill must be called exactly once"
    call = primitives.sigkill_calls[0]
    assert call["pane"] == _PANE, f"pane must be agent's tmux_session_name, got {call['pane']!r}"
    assert call["session_id"] == _AGENT_ID

    # Verify result
    assert result["status"] == "ok"
    assert result["killed_pids"] == [1234, 5678]
    assert result["window_killed"] is True

    # Verify events
    event_names = [e[0] for e in events]
    assert "hermes.kill.requested" in event_names
    assert "hermes.kill.succeeded" in event_names
    assert "argus.session.deregistered" in event_names
    assert "hermes.kill.failed" not in event_names


@pytest.mark.asyncio
async def test_kill_emits_requested_succeeded_deregistered() -> None:
    """hermes.kill.requested fires before sigkill; .succeeded + .deregistered fire after."""
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
        sigkill_result=KillResult(killed_pids=[42], window_killed=True),
    )
    conns, _ = _make_conns(with_agent_row=True)

    with _spawn_kill_ctx(primitives=primitives, conns=conns) as events:
        await shim.kill_agent(_AGENT_ID)

    event_names = [e[0] for e in events]
    assert event_names == [
        "hermes.kill.requested",
        "hermes.kill.succeeded",
        "argus.session.deregistered",
    ], f"unexpected event sequence: {event_names}"

    # requested event carries agent_id
    assert events[0][1]["agent_id"] == _AGENT_ID
    # succeeded event carries kill info
    succeeded_payload = events[1][1]
    assert succeeded_payload["agent_id"] == _AGENT_ID
    assert succeeded_payload["killed_pids"] == [42]
    assert succeeded_payload["window_killed"] is True


@pytest.mark.asyncio
async def test_kill_primitive_failure_emits_kill_failed_no_false_success() -> None:
    """Primitive failure → hermes.kill.failed emitted; hermes.kill.succeeded NOT emitted."""
    err = RejectError(
        reason="sigkill_test_failure",
        human_message="simulated sigkill error",
        correction_hint="test only",
    )
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
        sigkill_result=err,
    )
    conns, _ = _make_conns(with_agent_row=True)

    with _spawn_kill_ctx(primitives=primitives, conns=conns) as events:
        with pytest.raises(RejectError) as exc_info:
            await shim.kill_agent(_AGENT_ID)

    assert exc_info.value.reason == "sigkill_test_failure"

    event_names = [e[0] for e in events]
    assert "hermes.kill.failed" in event_names, "kill.failed must be emitted on primitive error"
    assert "hermes.kill.succeeded" not in event_names, (
        "kill.succeeded must NOT be emitted on failure"
    )
    assert "argus.session.deregistered" not in event_names


@pytest.mark.asyncio
async def test_kill_agent_not_found_emits_kill_failed() -> None:
    """kill_agent with no DB row → hermes.kill.failed; no sigkill call."""
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
    )
    conns, _ = _make_conns(with_agent_row=False)  # no row for agent

    with _spawn_kill_ctx(primitives=primitives, conns=conns) as events:
        with pytest.raises(RejectError) as exc_info:
            await shim.kill_agent(_AGENT_ID)

    assert exc_info.value.reason == "agent_not_found"
    assert len(primitives.sigkill_calls) == 0, "sigkill must not be called for unknown agent"
    event_names = [e[0] for e in events]
    assert "hermes.kill.failed" in event_names
    assert "hermes.kill.succeeded" not in event_names


# ---------------------------------------------------------------------------
# spawn tests
# ---------------------------------------------------------------------------


def _make_launch_spec(workdir: Path) -> LaunchSpec:
    return LaunchSpec(
        session_id=_SESSION_ID,
        pane=_PANE,
        workdir=workdir,
        hermes_id=_HERMES_ID,
        correlation_token=_CORR_TOKEN,
    )


@pytest.mark.asyncio
async def test_spawn_verified_emits_succeeded_and_registers() -> None:
    """verify_launch=True → hermes.spawn.succeeded + broker.register + argus.session.registered."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
    )
    conns, _ = _make_conns()

    with tempfile.TemporaryDirectory() as td:
        spec = _make_launch_spec(Path(td) / "workdir")
        setup = FakeSpawnSetup(spec)

        with _spawn_kill_ctx(
            primitives=primitives, setup=setup, conns=conns, broker=broker
        ) as events:
            result = await shim.spawn(_AGENT_ID, "worker", None)

    assert result["status"] == "ok"
    assert result["session_id"] == _SESSION_ID

    event_names = [e[0] for e in events]
    assert "hermes.spawn.succeeded" in event_names
    assert "argus.session.registered" in event_names
    assert "hermes.spawn.failed" not in event_names
    assert "argus.session.launch_failed" not in event_names

    # broker.register must have been called
    assert _SESSION_ID in transport._registrations, "broker.register must be called on success"
    stored_hermes_id, stored_token = transport._registrations[_SESSION_ID]
    assert stored_hermes_id == _HERMES_ID
    assert stored_token == _CORR_TOKEN


@pytest.mark.asyncio
async def test_spawn_succeeded_not_emitted_when_verify_false() -> None:
    """Invariant: hermes.spawn.succeeded ONLY after verified=True — never on False."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(
            verified=False, reason="test_readiness_timeout", signal_seen="none"
        ),
    )
    conns, conn = _make_conns()
    # Seed the registry row so teardown-parity can delete it
    conn.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claimed_by_agent_id, status)"
        " VALUES (?, ?, ?)",
        (_PANE, _AGENT_ID, "active"),
    )
    conn.commit()

    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td) / "workdir"
        workdir.mkdir()
        spec = _make_launch_spec(workdir)
        setup = FakeSpawnSetup(spec)

        with _spawn_kill_ctx(
            primitives=primitives, setup=setup, conns=conns, broker=broker
        ) as events:
            with pytest.raises(RejectError) as exc_info:
                await shim.spawn(_AGENT_ID, "worker", None)

    assert exc_info.value.reason == "spawn_verify_failed"

    event_names = [e[0] for e in events]
    # Invariant: NO .succeeded on verified=False
    assert "hermes.spawn.succeeded" not in event_names, (
        "hermes.spawn.succeeded must NOT be emitted when verified=False"
    )


@pytest.mark.asyncio
async def test_spawn_failed_loud_self_clean_teardown_parity() -> None:
    """verify_launch=False → .failed + .launch_failed + sigkill + workdir removed + row deleted."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(
            verified=False, reason="connection_inactive", signal_seen="none"
        ),
        sigkill_result=KillResult(killed_pids=[7777], window_killed=True),
    )
    conns, conn = _make_conns()
    # Pre-seed registry row — teardown-parity must delete it
    conn.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claimed_by_agent_id, status)"
        " VALUES (?, ?, ?)",
        (_PANE, _AGENT_ID, "active"),
    )
    conn.commit()

    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td) / "workdir"
        workdir.mkdir()
        spec = _make_launch_spec(workdir)
        setup = FakeSpawnSetup(spec)

        with _spawn_kill_ctx(
            primitives=primitives, setup=setup, conns=conns, broker=broker
        ) as events:
            with pytest.raises(RejectError) as exc_info:
                await shim.spawn(_AGENT_ID, "worker", None)

    assert exc_info.value.reason == "spawn_verify_failed"

    event_names = [e[0] for e in events]
    assert "hermes.spawn.failed" in event_names, "spawn.failed must be emitted"
    assert "argus.session.launch_failed" in event_names, "launch_failed must be emitted"
    assert "hermes.spawn.succeeded" not in event_names, "NO .succeeded on failure"
    assert "argus.session.registered" not in event_names, "NO .registered on failure"

    # Self-clean: process_tree_sigkill must have been called (not skipped — no zombie)
    assert len(primitives.sigkill_calls) == 1, "process_tree_sigkill must be called for self-clean"
    assert primitives.sigkill_calls[0]["pane"] == _PANE

    # Teardown-parity: workdir must be removed (LC-T34)
    assert not workdir.exists(), "workdir must be removed on spawn failure (LC-T34)"

    # Teardown-parity: registry row must be deleted (LC-T34)
    row = conn.execute(
        "SELECT 1 FROM claimed_sessions WHERE claimed_by_agent_id = ?", (_AGENT_ID,)
    ).fetchone()
    assert row is None, "claimed_sessions row must be removed on spawn failure (LC-T34)"

    # broker.register IS called (inside issue_launch per H6-recipe) even on failure;
    # CC never connected so the entry is orphaned but harmless (unique T per spawn).
    assert _SESSION_ID in transport._registrations, (
        "broker.register must be called by issue_launch regardless of verify_launch outcome"
    )


# ---------------------------------------------------------------------------
# R1: hermes.spawn.requested emitted on BOTH verified and failed paths
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_spawn_requested_emitted_verified_path() -> None:
    """R1 REVERT-PROVE: hermes.spawn.requested fires at start of spawn() on the verified path.

    REVERT-PROVE: without the emit("hermes.spawn.requested", ...) call, the captured events
    list would NOT contain "hermes.spawn.requested" and this assertion would fail.
    The test drives the real spawn() function (not a synthetic stand-in).
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
    )
    conns, _ = _make_conns()

    with tempfile.TemporaryDirectory() as td:
        spec = _make_launch_spec(Path(td) / "workdir")
        setup = FakeSpawnSetup(spec)

        with _spawn_kill_ctx(
            primitives=primitives, setup=setup, conns=conns, broker=broker
        ) as events:
            await shim.spawn(_AGENT_ID, "worker", None)

    event_names = [e[0] for e in events]
    assert "hermes.spawn.requested" in event_names, (
        "hermes.spawn.requested must be emitted on the verified path"
    )
    # requested must come before succeeded (authority-gate ordering)
    assert event_names.index("hermes.spawn.requested") < event_names.index(
        "hermes.spawn.succeeded"
    ), "hermes.spawn.requested must fire before hermes.spawn.succeeded"

    # Payload carries agent_id and role
    req_payload = next(p for n, p in events if n == "hermes.spawn.requested")
    assert req_payload["agent_id"] == str(_AGENT_ID)
    assert req_payload["role"] == "worker"


@pytest.mark.asyncio
async def test_spawn_requested_emitted_failed_path() -> None:
    """R1 REVERT-PROVE: hermes.spawn.requested fires at start of spawn() on the failed path.

    REVERT-PROVE: without the emit("hermes.spawn.requested", ...) call, the captured events
    list would NOT contain "hermes.spawn.requested" and this assertion would fail.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(
            verified=False, reason="test_readiness_timeout", signal_seen="none"
        ),
    )
    conns, conn = _make_conns()
    conn.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claimed_by_agent_id, status)"
        " VALUES (?, ?, ?)",
        (_PANE, _AGENT_ID, "active"),
    )
    conn.commit()

    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td) / "workdir"
        workdir.mkdir()
        spec = _make_launch_spec(workdir)
        setup = FakeSpawnSetup(spec)

        with _spawn_kill_ctx(
            primitives=primitives, setup=setup, conns=conns, broker=broker
        ) as events:
            with pytest.raises(RejectError):
                await shim.spawn(_AGENT_ID, "worker", None)

    event_names = [e[0] for e in events]
    assert "hermes.spawn.requested" in event_names, (
        "hermes.spawn.requested must be emitted even on the failed path"
    )
    # requested must come before failed
    assert event_names.index("hermes.spawn.requested") < event_names.index(
        "hermes.spawn.failed"
    ), "hermes.spawn.requested must fire before hermes.spawn.failed"


# ---------------------------------------------------------------------------
# R2: kill_agent teardown-parity — claimed_sessions row deleted on success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_kill_agent_deletes_claimed_sessions_row() -> None:
    """R2 REVERT-PROVE: successful kill_agent removes the claimed_sessions row.

    Injects an in-memory DB seeded with an active row. After kill_agent succeeds,
    queries the DB and asserts the row is GONE.

    REVERT-PROVE: without the DELETE block, the row would remain with status='active'
    and the query would return a non-None row, failing the `assert row is None`.
    """
    primitives = FakeSpawnPrimitives(
        verify_result=LaunchResult(verified=True, reason=None, signal_seen="both"),
        sigkill_result=KillResult(killed_pids=[4242], window_killed=True),
    )
    conns, conn = _make_conns(with_agent_row=True)

    with _spawn_kill_ctx(primitives=primitives, conns=conns) as events:
        result = await shim.kill_agent(_AGENT_ID)

    assert result["status"] == "ok"

    # Teardown-parity: the claimed_sessions row must be gone
    row = conn.execute(
        "SELECT 1 FROM claimed_sessions WHERE claimed_by_agent_id = ?", (_AGENT_ID,)
    ).fetchone()
    assert row is None, (
        "claimed_sessions row must be removed after successful kill_agent (teardown-parity)"
    )

    # Sanity: success events still emitted
    event_names = [e[0] for e in events]
    assert "hermes.kill.succeeded" in event_names
    assert "argus.session.deregistered" in event_names


# ---------------------------------------------------------------------------
# LOUD stub test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_loud_stub_raises_reject_error_phase6_not_built() -> None:
    """_LoudSpawnPrimitives directly raises RejectError(reason=phase6_primitives_not_built).

    NOTE: after F2 wiring, get_spawn_primitives() now returns _SessionSafetyAdapter by
    default. This test validates the LOUD stub class behaviour directly (not via factory)
    so the coverage is preserved even though the factory no longer returns it by default.
    See test_f2_default_spawn_primitives_is_adapter for the updated factory behaviour.
    """
    loud = shim._LoudSpawnPrimitives()
    with pytest.raises(RejectError) as exc_info:
        await loud.process_tree_sigkill("argus:some-pane", session_id="some-session")
    assert exc_info.value.reason == "phase6_primitives_not_built"

    with pytest.raises(RejectError) as exc_info2:
        await loud.verify_launch(
            "sess-x",
            pane="argus:some-pane",
            workdir=Path("/tmp/unused"),
        )
    assert exc_info2.value.reason == "phase6_primitives_not_built"


def test_f2_default_spawn_primitives_is_adapter() -> None:
    """F2: get_spawn_primitives() with no override returns _SessionSafetyAdapter (not LOUD stub).

    REVERT-PROVE: if get_spawn_primitives() still returned _LoudSpawnPrimitives, the
    isinstance assertion would fail because _LoudSpawnPrimitives is not _SessionSafetyAdapter.
    """
    old = shim._spawn_primitives_override
    shim._spawn_primitives_override = None
    try:
        adapter = shim.get_spawn_primitives()
        assert isinstance(adapter, shim._SessionSafetyAdapter), (
            f"F2: default must be _SessionSafetyAdapter, got {type(adapter).__name__}"
        )
    finally:
        shim._spawn_primitives_override = old


@pytest.mark.asyncio
async def test_f2_adapter_delegates_process_tree_sigkill(monkeypatch: pytest.MonkeyPatch) -> None:
    """F2: _SessionSafetyAdapter.process_tree_sigkill delegates to session_safety (real path).

    REVERT-PROVE: if the adapter hardcoded a return value instead of delegating, the
    captured `calls` list would be empty and the assertion would fail. The test exercises
    the real import+call chain: adapter → import artemis.exec.session_safety →
    _ss.process_tree_sigkill.
    """
    import artemis.exec.session_safety as ss_mod

    calls: list[dict] = []

    async def _fake_kill(pane: str, *, session_id: str | None = None) -> KillResult:
        calls.append({"pane": pane, "session_id": session_id})
        return KillResult(killed_pids=[42], window_killed=True)

    monkeypatch.setattr(ss_mod, "process_tree_sigkill", _fake_kill)
    adapter = shim._SessionSafetyAdapter()
    result = await adapter.process_tree_sigkill("argus:test-pane", session_id="sess-x")

    assert len(calls) == 1, "session_safety.process_tree_sigkill must be called"
    assert calls[0]["pane"] == "argus:test-pane"
    assert calls[0]["session_id"] == "sess-x"
    assert result.killed_pids == [42]
    assert result.window_killed is True


@pytest.mark.asyncio
async def test_f2_adapter_delegates_verify_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    """F2: _SessionSafetyAdapter.verify_launch delegates to session_safety (real path).

    REVERT-PROVE: if the adapter returned a fixed LaunchResult instead of delegating,
    the captured `calls` list would be empty and the assertion would fail.
    """
    import artemis.exec.session_safety as ss_mod

    calls: list[dict] = []

    async def _fake_verify(
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
        **_: object,
    ) -> LaunchResult:
        calls.append({"session_id": session_id, "pane": pane})
        return LaunchResult(verified=True, reason=None, signal_seen="pane_ready")

    monkeypatch.setattr(ss_mod, "verify_launch", _fake_verify)
    adapter = shim._SessionSafetyAdapter()
    result = await adapter.verify_launch(
        "sess-y",
        pane="argus:verify-pane",
        workdir=Path("/tmp/unused"),
        timeout_s=5.0,
        readiness=ReadinessCheck.PANE_READY,
    )

    assert len(calls) == 1, "session_safety.verify_launch must be called"
    assert calls[0]["session_id"] == "sess-y"
    assert calls[0]["pane"] == "argus:verify-pane"
    assert result.verified is True
