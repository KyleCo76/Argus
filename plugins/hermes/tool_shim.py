"""Hermes plugin tool re-export shim — 12 tool function skeletons (V3 Phase P).

P-W2 owns: send_message + read_message + routing intercept + attribution.
P-W4 (kill/spawn) + P-W5 (9 internal tools) slot into the broker/conns seam
established here — leave their stubs intact.
"""
from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn, Protocol

from pydantic import BaseModel

from argus.errors import RejectError
from argus.exec.session_safety import KillResult, LaunchResult, ReadinessCheck
from argus.permissions.rules import PermissionResult, ResolvedRequest, evaluate
from argus.plugin.argus_internal_signals import _write_audit_row
from argus.plugin.hermes_name_resolver import AgentId, resolve_address
from plugins.hermes.hermes_client import (
    HermesBrokerClient,
    LiveHermesTransport,
    ReadResult,
    SendResult,
)

_log = logging.getLogger(__name__)

_acl_warning_emitted = False  # emit II.7 ACL gate warning once per process (CEO A2)

_STUB: dict[str, str] = {
    "status": "not_wired",
    "detail": "P-W stub; pending worker implementation",
}


# ---------------------------------------------------------------------------
# Broker acquisition seam (P-W2 owns; P-W4/P-W5 consume)
# ---------------------------------------------------------------------------

# Test injection point: replace with HermesBrokerClient(FakeHermesTransport()) in tests.
_broker_override: HermesBrokerClient | None = None


def get_broker() -> HermesBrokerClient:
    """Return the process broker client.

    Production: LiveHermesTransport (loud stub until Track H lands — expected/correct).
    Tests: inject via _broker_override before calling send_message/read_message.
    """
    if _broker_override is not None:
        return _broker_override
    return HermesBrokerClient(LiveHermesTransport())


# ---------------------------------------------------------------------------
# DB-connection seam for resolve_address
# ---------------------------------------------------------------------------
# Decision: hermes_names + sessions + claimed_sessions all live in the SAME
# argus.db (single-file architecture confirmed by migration list). Production
# opens one short-lived sync sqlite3 connection and passes it for both
# hermes_conn and sessions_conn. wf_conn=None (workforce optional).
# Tests inject an in-memory sqlite3 connection via _resolver_conns_override.


@dataclass
class _ResolverConns:
    hermes_conn: sqlite3.Connection
    sessions_conn: sqlite3.Connection
    wf_conn: sqlite3.Connection | None


# Test injection point: set to _ResolverConns wrapping sqlite3.connect(":memory:").
_resolver_conns_override: _ResolverConns | None = None


def get_resolver_conns() -> _ResolverConns:
    """Return DB connections for resolve_address.

    Production: short-lived sqlite3 connection to argus.db (same file as
    get_db(); all hermes_names/sessions/claimed_sessions tables co-located).
    The connection is owned by the caller and must be closed after use.
    Tests: inject via _resolver_conns_override (in-memory, caller owns lifecycle).
    """
    if _resolver_conns_override is not None:
        return _resolver_conns_override
    # lazy import: avoids importing daemon modules at plugin module-load time
    from argus.daemon.hierarchy_resolver import _resolve_argus_db_path  # noqa: PLC0415

    path = str(_resolve_argus_db_path())
    conn = sqlite3.connect(path)
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


# ---------------------------------------------------------------------------
# P-W4: spawn / kill seams — emit, SpawnPrimitives, SpawnSetup
# ---------------------------------------------------------------------------

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


async def _default_emit(event_name: str, payload: dict[str, Any]) -> None:
    _log.info("hermes.event name=%s payload=%s", event_name, payload)


# Test injection point: replace with a capturing async callable in tests.
_emit_override: EmitFn | None = None


def get_emit_fn() -> EmitFn:
    if _emit_override is not None:
        return _emit_override
    return _default_emit


@dataclass(frozen=True)
class LaunchSpec:
    """Pre-verify launch parameters produced by issue_launch."""

    session_id: str
    pane: str  # tmux target (session:window[.pane])
    workdir: Path
    hermes_id: AgentId
    correlation_token: str


class SpawnPrimitives(Protocol):
    """FROZEN v1.1 Phase-6 seam: {verify_launch, process_tree_sigkill}.

    Production impl: argus.exec.session_safety (Phase 6, concurrent build).
    Tests inject FakeSpawnPrimitives.
    """

    async def verify_launch(
        self,
        session_id: str,
        *,
        pane: str,
        workdir: Path,
        timeout_s: float = 15.0,
        readiness: ReadinessCheck = ReadinessCheck.BOTH,
    ) -> LaunchResult: ...

    async def process_tree_sigkill(
        self,
        pane: str,
        *,
        session_id: str | None = None,
    ) -> KillResult: ...


class _LoudSpawnPrimitives:
    """LOUD stub: raises RejectError until Phase 6 wires the real impl."""

    def _reject(self) -> NoReturn:
        raise RejectError(
            reason="phase6_primitives_not_built",
            human_message=(
                "Phase 6 (session_safety) primitives not yet wired. "
                "Inject SpawnPrimitives via _spawn_primitives_override for tests."
            ),
            correction_hint=(
                "Phase 6 (tl-argus) must build and wire process_tree_sigkill / verify_launch."
            ),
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
        self._reject()

    async def process_tree_sigkill(
        self,
        pane: str,
        *,
        session_id: str | None = None,
    ) -> KillResult:
        self._reject()


# Test injection point: replace with FakeSpawnPrimitives in tests.
_spawn_primitives_override: SpawnPrimitives | None = None


def get_spawn_primitives() -> SpawnPrimitives:
    """Return the injectable Phase-6 primitive seam (LOUD stub until Phase 6 lands)."""
    if _spawn_primitives_override is not None:
        return _spawn_primitives_override
    return _LoudSpawnPrimitives()


class SpawnSetup(Protocol):
    """Pre-verify launch step: tmux new-window + workdir + config.

    Not in FROZEN interface; injectable so tests bypass real subprocess calls.
    """

    async def issue_launch(
        self,
        agent_id: AgentId,
        role: str,
        parent_id: AgentId | None,
    ) -> LaunchSpec: ...


class _LoudSpawnSetup:
    """LOUD stub: raises RejectError until spawn launch is wired (Phase 6 concurrent)."""

    async def issue_launch(
        self,
        agent_id: AgentId,
        role: str,
        parent_id: AgentId | None,
    ) -> LaunchSpec:
        raise RejectError(
            reason="phase6_primitives_not_built",
            human_message=(
                "Hermes spawn launch setup not yet wired (Phase 6 concurrent). "
                "Inject SpawnSetup via _spawn_setup_override for tests."
            ),
            correction_hint="Phase 6 (tl-argus) must build and wire the tmux spawn launch path.",
        )


# Test injection point: replace with FakeSpawnSetup in tests.
_spawn_setup_override: SpawnSetup | None = None


def get_spawn_setup() -> SpawnSetup:
    """Return the injectable spawn-setup (issue_launch) seam (LOUD stub until Phase 6 lands)."""
    if _spawn_setup_override is not None:
        return _spawn_setup_override
    return _LoudSpawnSetup()


# --- Pydantic input models (used in main.py via .model_json_schema() for MCP inputSchema) ---


class SendMessageInput(BaseModel):
    target: str
    payload: str
    effective_sender: AgentId | None = None  # II.7 ACL gate; None → self-attribution


class ReadMessageInput(BaseModel):
    message_id: str


class AckMessageInput(BaseModel):
    message_id: str


class ListAgentsInput(BaseModel):
    active_only: bool = True


class SpawnInput(BaseModel):
    agent_id: AgentId
    role: str
    parent_id: AgentId | None = None


class KillAgentInput(BaseModel):
    agent_id: AgentId


class DlqListInput(BaseModel):
    limit: int = 100


class AuditQueryInput(BaseModel):
    filter_spec: dict[str, Any]


class BudgetReportInput(BaseModel):
    scope: str


class BudgetSetInput(BaseModel):
    scope: str
    limit: int


class RegisterNameInput(BaseModel):
    name: str
    agent_id: AgentId


class DeregisterNameInput(BaseModel):
    name: str


# --- Tool implementations ---


async def send_message(
    target: str,
    payload: str,
    effective_sender: AgentId | None = None,
) -> dict[str, Any]:
    # lazy import: avoids circular dep — mcp_server may load hermes plugin at startup;
    # promote to top-level when plugin→daemon dep direction stabilizes (post-P-W2)
    from argus.daemon.mcp_server import _caller_context_var  # noqa: PLC0415

    caller_ctx = _caller_context_var.get()
    if caller_ctx is None:
        return {"error": "acl_unavailable", "message": "caller context not bound"}

    # Attribution trust root: sender ALWAYS from caller_ctx.agent_id (#60-B / AGREED §3).
    # No caller-supplied field can override this — there is no path to the broker except
    # through this function, and this function reads only caller_ctx.agent_id here.
    sender_uuid: str = caller_ctx.agent_id

    # ACL gate for effective_sender cross-attribution (II.7, preserved from V2).
    # Self-impersonation (effective_sender == caller_agent_id or None) bypasses the gate —
    # semantically a no-op; no privilege escalation possible.
    if effective_sender is not None and effective_sender != caller_ctx.agent_id:
        global _acl_warning_emitted
        if not _acl_warning_emitted:
            _log.warning("II.7 ACL gate + audit row active (effective_sender cross-attribution)")
            _acl_warning_emitted = True

        from argus._interfaces import CallerContext  # noqa: PLC0415

        cc: CallerContext = {
            "caller_session_id": caller_ctx.session_id,
            "caller_role": caller_ctx.role,
            "target_plugin_id": "hermes",
            "issued_at": time.time(),
            "hmac_signature": "",  # Phase E stub; not enforced pre-E
        }
        request = ResolvedRequest(
            op_name="send_message_effective_sender",
            caller_context=cc,
            target_agent_id=effective_sender,
            relationship="unrelated",
            is_primary=False,
            is_direct_parent=False,
            break_glass_token_present=False,
            caller_agent_id=caller_ctx.agent_id,
            effective_sender_target=effective_sender,
        )
        permission: PermissionResult = evaluate(request)
        if not permission.allowed:
            if permission.sub_code == "SIBLING_PM_IMPERSONATION_FORBIDDEN":
                return {
                    "error": permission.sub_code,
                    "message": "sibling-PM impersonation forbidden",
                }
            return {
                "error": "effective_sender_acl_denied",
                "sub_code": permission.sub_code,
            }

    # Routing intercept: #name → agent_id (AGREED §2 send_message row).
    # RejectError on unresolvable target propagates as hermes.message.rejected.
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        resolved = resolve_address(
            conns.hermes_conn,
            conns.sessions_conn,
            conns.wf_conn,
            caller_ctx.agent_id,
            target,
        )
    finally:
        if _owns_conn:
            conns.hermes_conn.close()

    if isinstance(resolved, dict):
        # Informational response (#ceo gap-window — primary not yet registered)
        return resolved

    recipient_uuid: str = resolved

    # Deliver via broker (sender_uuid always from caller_ctx — attribution enforced above)
    broker = get_broker()
    result: SendResult = await broker.send(sender_uuid, recipient_uuid, payload)

    # Audit row — written post-broker-call per W1 §F.3 BINDING
    _write_audit_row(
        ts=int(time.time()),
        source="argus_fastpath",
        agent_id=caller_ctx.agent_id,
        plugin_id="hermes",
        event_type="send_message_effective_sender" if effective_sender else "send_message",
        details=json.dumps({"target": target}),
        actor_role=caller_ctx.role,
        effective_sender=effective_sender,
        final_effective_sender_at_recipient=(
            effective_sender if effective_sender else caller_ctx.agent_id
        ),
    )

    return result.model_dump()


async def read_message(message_id: str) -> dict[str, Any]:
    broker = get_broker()
    result: ReadResult = await broker.read(message_id)
    return result.model_dump()


async def ack_message(message_id: str) -> dict[str, Any]:
    return dict(_STUB)


async def list_agents(active_only: bool = True) -> dict[str, Any]:
    return dict(_STUB)


async def spawn(
    agent_id: AgentId,
    role: str,
    parent_id: AgentId | None = None,
) -> dict[str, Any]:
    """Launch a new Hermes-connected agent session, verify it, register it.

    Caller contract (AGREED §5 + FROZEN v1.1):
      issue_launch → verify_launch(readiness=BOTH, keys on connection_active)
      verified=True  → broker.register + hermes.spawn.succeeded + argus.session.registered
      verified=False → hermes.spawn.failed + argus.session.launch_failed
                       + process_tree_sigkill self-clean + workdir/registry teardown (LC-T34)

    Invariant: hermes.spawn.succeeded is emitted ONLY after verified=True.
    """
    emit = get_emit_fn()
    setup = get_spawn_setup()
    primitives = get_spawn_primitives()
    broker = get_broker()

    # Issue launch: tmux new-window + workdir + launch config (stubbed until Phase 6)
    spec: LaunchSpec = await setup.issue_launch(agent_id, role, parent_id)

    # Verify launch — readiness=BOTH keys on connection_active (AGREED §5 / FROZEN v1.1)
    result: LaunchResult = await primitives.verify_launch(
        spec.session_id,
        pane=spec.pane,
        workdir=spec.workdir,
        timeout_s=15.0,
        readiness=ReadinessCheck.BOTH,
    )

    if result.verified:
        # Register verified session with Hermes broker (AGREED §4)
        await broker.register(spec.session_id, spec.hermes_id, spec.correlation_token)
        await emit(
            "hermes.spawn.succeeded",
            {
                "agent_id": str(agent_id),
                "session_id": spec.session_id,
                "signal_seen": result.signal_seen,
            },
        )
        await emit(
            "argus.session.registered",
            {"agent_id": str(agent_id), "session_id": spec.session_id},
        )
        return {
            "status": "ok",
            "session_id": spec.session_id,
            "hermes_id": str(spec.hermes_id),
        }

    # Failure path: LOUD + self-clean + teardown-parity (LC-T34, no zombie)
    _log.error(
        "spawn: verify_launch failed agent_id=%s session_id=%s reason=%s",
        agent_id,
        spec.session_id,
        result.reason,
    )
    await emit(
        "hermes.spawn.failed",
        {
            "agent_id": str(agent_id),
            "session_id": spec.session_id,
            "reason": result.reason,
        },
    )
    await emit(
        "argus.session.launch_failed",
        {"agent_id": str(agent_id), "session_id": spec.session_id},
    )

    # Self-clean: SIGKILL tree (PA-1 — primitive, not bare op)
    await primitives.process_tree_sigkill(spec.pane, session_id=spec.session_id)

    # Teardown-parity: remove workdir + claimed_sessions row (LC-T34)
    if spec.workdir.exists():
        try:
            shutil.rmtree(spec.workdir)
        except OSError:
            _log.warning("spawn: failed to remove workdir %s", spec.workdir, exc_info=True)

    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        conns.sessions_conn.execute(
            "DELETE FROM claimed_sessions WHERE claimed_by_agent_id = ?",
            (str(agent_id),),
        )
        conns.sessions_conn.commit()
    except Exception:
        _log.warning(
            "spawn: failed to remove claimed_sessions row for %s", agent_id, exc_info=True
        )
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    raise RejectError(
        reason="spawn_verify_failed",
        human_message=f"Launch verification failed for agent {agent_id!r}: {result.reason}",
        correction_hint=(
            "Inspect verify_launch reason; check pane health and Hermes connection_active."
        ),
    )


async def kill_agent(agent_id: AgentId) -> dict[str, Any]:
    """Kill an agent session via process_tree_sigkill (PA-1: NOT a bare op).

    Routing: claimed_sessions.tmux_session_name → process_tree_sigkill(pane)
    Events: hermes.kill.requested (before) → hermes.kill.succeeded + argus.session.deregistered
            (on failure) → hermes.kill.failed
    No orphan PID guarantee: process_tree_sigkill is the evidence (V2 bare-op defect fix).
    """
    emit = get_emit_fn()
    await emit("hermes.kill.requested", {"agent_id": str(agent_id)})

    # Resolve pane from claimed_sessions (claimed_by_agent_id → tmux_session_name)
    conns = get_resolver_conns()
    _owns_conn = _resolver_conns_override is None
    try:
        row = conns.sessions_conn.execute(
            "SELECT tmux_session_name FROM claimed_sessions"
            " WHERE claimed_by_agent_id = ? AND status = 'active'",
            (str(agent_id),),
        ).fetchone()
    finally:
        if _owns_conn:
            conns.sessions_conn.close()

    if row is None:
        await emit("hermes.kill.failed", {"agent_id": str(agent_id), "reason": "agent_not_found"})
        raise RejectError(
            reason="agent_not_found",
            human_message=f"No active session for agent {agent_id!r} in claimed_sessions",
            correction_hint="Check that the agent is registered and its status is 'active'.",
        )

    pane: str = row[0]
    primitives = get_spawn_primitives()

    # Route to process_tree_sigkill (PA-1: NOT a bare admin-socket kill op)
    try:
        kill_result: KillResult = await primitives.process_tree_sigkill(
            pane, session_id=str(agent_id)
        )
    except Exception as exc:
        _log.error("kill_agent: process_tree_sigkill failed agent_id=%s: %s", agent_id, exc)
        await emit(
            "hermes.kill.failed",
            {"agent_id": str(agent_id), "pane": pane, "reason": str(exc)},
        )
        if isinstance(exc, RejectError):
            raise
        raise RejectError(
            reason="kill_failed",
            human_message=f"process_tree_sigkill failed for agent {agent_id!r}: {exc}",
            correction_hint="Check that the pane exists and the process tree is accessible.",
        ) from exc

    # Confirmed teardown: no orphan PID (process_tree_sigkill guarantee)
    await emit(
        "hermes.kill.succeeded",
        {
            "agent_id": str(agent_id),
            "pane": pane,
            "killed_pids": kill_result.killed_pids,
            "window_killed": kill_result.window_killed,
        },
    )
    await emit("argus.session.deregistered", {"agent_id": str(agent_id)})

    return {
        "status": "ok",
        "killed_pids": kill_result.killed_pids,
        "window_killed": kill_result.window_killed,
    }


async def dlq_list(limit: int = 100) -> dict[str, Any]:
    return dict(_STUB)


async def audit_query(filter_spec: dict[str, Any]) -> dict[str, Any]:
    return dict(_STUB)


async def budget_report(scope: str) -> dict[str, Any]:
    return dict(_STUB)


async def budget_set(scope: str, limit: int) -> dict[str, Any]:
    return dict(_STUB)


async def register_name(name: str, agent_id: AgentId) -> dict[str, Any]:
    return dict(_STUB)


async def deregister_name(name: str) -> dict[str, Any]:
    return dict(_STUB)
