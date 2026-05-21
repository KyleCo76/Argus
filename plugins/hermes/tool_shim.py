"""Hermes plugin tool re-export shim — 12 tool function skeletons (V2 Phase II wave-1).

Wave-1: stubs return not_wired placeholder. II.2 wires actual admin-socket calls.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from pydantic import BaseModel

from argus.permissions.rules import PermissionResult, ResolvedRequest, evaluate
from argus.plugin.argus_internal_signals import _write_audit_row
from argus.plugin.hermes_name_resolver import AgentId

_log = logging.getLogger(__name__)

_acl_warning_emitted = False  # emit II.7 ACL gate warning once per process (CEO A2)

_STUB: dict[str, str] = {
    "status": "not_wired",
    "detail": "wave-1 skeleton; II.2 wires admin-socket",
}


# --- Pydantic input models (used in main.py via .model_json_schema() for MCP inputSchema) ---


class SendMessageInput(BaseModel):
    target: str
    payload: str
    message_type: str = "TASK_ASSIGN"
    urgency: str = "normal"
    effective_sender: AgentId | None = None  # II.7 wires ACL; None → daemon treats as actual_sender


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


# --- Tool function stubs (II.2 wires real admin-socket calls) ---


async def send_message(
    target: str,
    payload: str,
    message_type: str = "TASK_ASSIGN",
    urgency: str = "normal",
    effective_sender: AgentId | None = None,
) -> dict[str, Any]:
    # lazy import: avoids circular dep — mcp_server may load hermes plugin at startup;
    # promote to top-level when plugin→daemon dep direction stabilizes (post-II.2 W4)
    from argus.daemon.mcp_server import _caller_context_var  # noqa: PLC0415

    caller_ctx = _caller_context_var.get()

    # Self-impersonation ACL-skip: when effective_sender == caller_agent_id (or None),
    # the ACL gate is bypassed. Safe because self-impersonation is semantically a no-op
    # (sender == effective_sender → no privilege escalation possible). Comment retained
    # per CEO §13 W3 F-MINOR-1; remove if future policy treats self-impersonation as
    # auditable distinct from no-effective-sender.
    if effective_sender is not None and (
        caller_ctx is None or effective_sender != caller_ctx.agent_id
    ):
        if caller_ctx is None:
            return {"error": "acl_unavailable", "message": "caller context not bound"}

        global _acl_warning_emitted
        if not _acl_warning_emitted:
            _log.warning(
                "II.7 ACL gate + audit row active; Argus router not yet load-bearing pre-II.2"
            )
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

    # Wave-1 stub: II.2 wires real admin-socket call here
    result = dict(_STUB)

    # Audit row — written post-(stub-)Hermes-call per W1 §F.3 BINDING
    _write_audit_row(
        ts=int(time.time()),
        source="argus_fastpath",
        agent_id=caller_ctx.agent_id if caller_ctx else None,
        plugin_id="hermes",
        event_type="send_message_effective_sender" if effective_sender else "send_message",
        details=json.dumps({"target": target, "message_type": message_type}),
        actor_role=caller_ctx.role if caller_ctx else None,
        effective_sender=effective_sender,
        final_effective_sender_at_recipient=(
            effective_sender if effective_sender else (
                caller_ctx.agent_id if caller_ctx else None
            )
        ),
    )

    return result


async def read_message(message_id: str) -> dict[str, Any]:
    return dict(_STUB)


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
