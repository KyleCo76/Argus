"""Hermes plugin tool re-export shim — 12 tool function skeletons (V2 Phase II wave-1).

Wave-1: stubs return not_wired placeholder. II.2 wires actual admin-socket calls.
"""
from __future__ import annotations

import logging
from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints

_log = logging.getLogger(__name__)

# TODO: from argus.plugin.hermes_name_resolver import AgentId once name-keyed-translation-w1 lands
AgentId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")]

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
    return dict(_STUB)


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
