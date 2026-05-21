"""Hermes plugin MCP server entrypoint (V2 Phase II wave-1 skeleton).

Registers 12 Hermes tool stubs via stdio MCP transport. II.2 wires
admin-socket calls; wave-1 stubs return not_wired placeholder.

Pattern: plugins/workforce/main.py (stdio transport, mcp.server.Server).
Tool schema: Pydantic model_json_schema() per argus/daemon/mcp_server.py pattern.
"""
from __future__ import annotations

import json
import logging
import sys
from typing import Any

import anyio
import mcp.types as mcp_types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from plugins.hermes import _HERMES_TOOL_NAMES
from plugins.hermes.tool_shim import (
    AckMessageInput,
    AuditQueryInput,
    BudgetReportInput,
    BudgetSetInput,
    DeregisterNameInput,
    DlqListInput,
    KillAgentInput,
    ListAgentsInput,
    ReadMessageInput,
    RegisterNameInput,
    SendMessageInput,
    SpawnInput,
    ack_message,
    audit_query,
    budget_report,
    budget_set,
    deregister_name,
    dlq_list,
    kill_agent,
    list_agents,
    read_message,
    register_name,
    send_message,
    spawn,
)

_log = logging.getLogger(__name__)

_PLUGIN_NAME = "hermes"

_TOOL_DESCRIPTIONS: dict[str, str] = {
    "send_message": "Send a message to another agent (name-keyed or agent_id-keyed)",
    "read_message": "Read a message by message_id",
    "ack_message": "Acknowledge a message by message_id",
    "list_agents": "List known agents (active_only=True by default)",
    "spawn": "Spawn a new agent and issue a session token (admin-gated)",
    "kill_agent": "Kill an agent by agent_id (admin-gated)",
    "dlq_list": "List dead-letter queue entries (admin-only)",
    "audit_query": "Query the audit log with a filter spec (admin-only)",
    "budget_report": "Report token budget for a scope (PM-or-above)",
    "budget_set": "Set token budget for a scope (PM-or-above)",
    "register_name": "Register a human-readable name for an agent_id",
    "deregister_name": "Deregister a human-readable name mapping",
}

_INPUT_MODELS = {
    "send_message": SendMessageInput,
    "read_message": ReadMessageInput,
    "ack_message": AckMessageInput,
    "list_agents": ListAgentsInput,
    "spawn": SpawnInput,
    "kill_agent": KillAgentInput,
    "dlq_list": DlqListInput,
    "audit_query": AuditQueryInput,
    "budget_report": BudgetReportInput,
    "budget_set": BudgetSetInput,
    "register_name": RegisterNameInput,
    "deregister_name": DeregisterNameInput,
}

_TOOL_DISPATCH: dict[str, Any] = {
    "send_message": send_message,
    "read_message": read_message,
    "ack_message": ack_message,
    "list_agents": list_agents,
    "spawn": spawn,
    "kill_agent": kill_agent,
    "dlq_list": dlq_list,
    "audit_query": audit_query,
    "budget_report": budget_report,
    "budget_set": budget_set,
    "register_name": register_name,
    "deregister_name": deregister_name,
}


def _build_server() -> Server:
    srv = Server(_PLUGIN_NAME)

    @srv.list_tools()
    async def _list_tools() -> list[mcp_types.Tool]:
        return [
            mcp_types.Tool(
                name=name,
                description=_TOOL_DESCRIPTIONS[name],
                inputSchema=_INPUT_MODELS[name].model_json_schema(),
            )
            for name in _HERMES_TOOL_NAMES
        ]

    @srv.call_tool()
    async def _call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> list[mcp_types.TextContent]:
        args = arguments or {}
        fn = _TOOL_DISPATCH.get(name)
        if fn is None:
            raise ValueError(f"Unknown Hermes tool: {name!r}")
        result = await fn(**args)
        return [mcp_types.TextContent(type="text", text=json.dumps(result))]

    return srv


async def _run() -> None:
    srv = _build_server()
    opts = srv.create_initialization_options()
    async with stdio_server() as (read_stream, write_stream):
        await srv.run(read_stream, write_stream, opts)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    anyio.run(_run)
