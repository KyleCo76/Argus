"""Hermes plugin tool re-export shim — 12 tool function skeletons (V3 Phase P).

P-W2 owns: send_message + read_message + routing intercept + attribution.
P-W4 (kill/spawn) + P-W5 (9 internal tools) slot into the broker/conns seam
established here — leave their stubs intact.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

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
    return dict(_STUB)


async def kill_agent(agent_id: AgentId) -> dict[str, Any]:
    return dict(_STUB)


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
