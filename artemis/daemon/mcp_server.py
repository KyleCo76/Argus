"""Argus daemon MCP-over-HTTP server layer.

Wraps mcp.server.lowlevel.Server in Starlette + Uvicorn ASGI.

TCP-localhost only: the app returned by create_mcp_server() must be bound
to 127.0.0.1 (loopback) by the caller. Binding to 0.0.0.0 or any public
interface is not supported and would violate the daemon's security boundary.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import re
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import mcp.types as mcp_types
from mcp.server.lowlevel import Server
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.server.sse import SseServerTransport
from pydantic import AnyUrl
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

from artemis._interfaces import PLUGIN_TOOL_NAME_PREFIX_SEP, CallerContext, Database
from artemis.daemon.event_stream import emit as emit_event
from artemis.daemon.token_issuer import hash_token
from artemis.db import get_db
from artemis.errors import RejectError
from artemis.exec import bg_procs as exec_bg_procs
from artemis.exec import output as exec_output
from artemis.exec import queue as exec_queue
from artemis.plugin.aggregator import PluginAggregatorImpl, _unprefix_resource_uri

# session_id -> last-seen env_hash; used to detect session_env_changed events
_prev_env_hash: dict[str, str] = {}

# Phase D: authenticated agent_id for the current SSE connection. Set in
# handle_sse from request.state.argus_agent_id (resolved by XArtemisTokenAuthMiddleware).
# Accessible in _call_tool handlers via contextvars — SSE is one long-lived
# connection, so the contextvar flows through all tool calls for that connection.
_caller_agent_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "argus_caller_agent_id", default="<unknown>"
)

_ERRAND_DB_PATH = Path("~/.artemis/plugins/workforce/errands.db").expanduser()

CallerRole = Literal["ceo", "pm", "tl", "worker", "errand", "unknown"]


@dataclass(frozen=True, slots=True)
class _CallerContext:
    """Immutable caller triple bound per SSE connection in handle_sse.

    Extends the single-field _caller_agent_id_var to carry role + session_id
    for II.7 Fast-Path ACL. W4 lifespan integration consumes session_id for
    audit row join-key; W2 populates it from sessions.id lookup at handle_sse.
    """

    agent_id: str
    role: CallerRole
    session_id: str


_caller_context_var: contextvars.ContextVar[_CallerContext | None] = contextvars.ContextVar(
    "argus_caller_context", default=None
)


def _resolve_caller_role(agent_id: str) -> CallerRole:
    """Return role for agent_id: ceo/pm/tl/worker/errand.

    Errand DB check takes precedence over prefix (active errand sessions may
    have any agent_id prefix style). Pattern-matching for hierarchy roles per
    §4 Option A (no role column in claimed_sessions at Phase E).
    """
    # Errand override: active errand session wins regardless of prefix
    if _ERRAND_DB_PATH.exists():
        try:
            with sqlite3.connect(_ERRAND_DB_PATH) as _conn:
                _row = _conn.execute(
                    "SELECT errand_id FROM errands"
                    " WHERE errand_id = ? AND status = 'active' LIMIT 1",
                    (agent_id,),
                ).fetchone()
            if _row is not None:
                return "errand"
        except Exception:
            pass
    # Hierarchy role from agent_id prefix (canonical naming convention)
    if agent_id.startswith("ceo-"):
        return "ceo"
    if agent_id.startswith("pm-"):
        return "pm"
    if agent_id.startswith("tl-"):
        return "tl"
    return "worker"


def _extract_token(request: Request) -> str | None:
    """Extract the auth token from the request (v1: X-Artemis-Token header).

    v2 extension point: add a token_source config-knob branch to also read from
    request.path_params["session_token"] for URL-path mode (see
    phase-a-url-path-fallback.md Design Point 2). The call site in
    XArtemisTokenAuthMiddleware.dispatch() is unchanged — only this function grows.
    """
    return request.headers.get("x-artemis-token")


def _auth_error(message: str) -> Response:
    return JSONResponse(
        {"jsonrpc": "2.0", "error": {"code": -32001, "message": message}, "id": None},
        status_code=401,
    )


# Phase 4 Sentinel monitor reference — set by server.py lifespan after monitor starts.
_sentinel_monitor: Any = None


def set_sentinel_monitor(monitor: Any) -> None:
    """Register the Phase 4 SentinelMonitor instance for MCP tool dispatch."""
    global _sentinel_monitor
    _sentinel_monitor = monitor


class XArtemisTokenAuthMiddleware(BaseHTTPMiddleware):
    """Per-request auth: validates X-Artemis-Token against sessions.token_hash.

    On success: sets request.state.argus_agent_id from sessions.agent_id
    (registry-authoritative; any X-Artemis-Agent-Id request header is ignored).
    On failure: returns HTTP 401 + JSON-RPC error body without reaching the handler.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        token = _extract_token(request)
        if token is None:
            return _auth_error("Unauthenticated: missing X-Artemis-Token")

        db: Database = await get_db()
        row = await db.fetch_one(
            "SELECT agent_id FROM sessions WHERE token_hash = ? AND status = 'active'",
            (hash_token(token),),
        )
        if row is None:
            return _auth_error("Unauthenticated: invalid X-Artemis-Token")

        # X-Artemis-Agent-Id header from the client is intentionally ignored.
        # Identity is bound from the registry lookup result only.
        request.state.argus_agent_id = row["agent_id"]
        return await call_next(request)


async def create_mcp_server(
    daemon_port: int = 8765,
    *,
    aggregator: PluginAggregatorImpl | None = None,
) -> Starlette:
    """Return the Starlette ASGI app with mcp.server.lowlevel.Server wired in.

    The caller (W4's argus/daemon/server.py at startup) passes the returned
    Starlette app to uvicorn.run(..., host='127.0.0.1', port=daemon_port).
    """
    mcp = Server("artemis")
    sse = SseServerTransport("/messages/")

    # ------------------------------------------------------------------
    # Phase C MCP tools: run_command, cancel_command, tail_command
    # ------------------------------------------------------------------

    @mcp.list_tools()
    async def _list_tools() -> list[mcp_types.Tool]:
        static_tools = [
            mcp_types.Tool(
                name="run_command",
                description="Run a command in a session's exec pane and return structured result",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "command": {"type": "string"},
                        "timeout": {"type": "number"},
                    },
                    "required": ["session_id", "command"],
                },
            ),
            mcp_types.Tool(
                name="cancel_command",
                description="Cancel an in-flight command by cmd_id (SIGTERM → SIGKILL-after-5s)",
                inputSchema={
                    "type": "object",
                    "properties": {"cmd_id": {"type": "string"}},
                    "required": ["cmd_id"],
                },
            ),
            mcp_types.Tool(
                name="tail_command",
                description="Return the last N lines of a completed command's output",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "cmd_id": {"type": "string"},
                        "lines": {"type": "integer", "default": 500},
                    },
                    "required": ["cmd_id"],
                },
            ),
            # Phase D lifecycle tools
            mcp_types.Tool(
                name="close_session",
                description=(
                    "Close a session by agent_id. graceful=True issues /exit +"
                    " waits up to grace_seconds; force=True or timeout escalates"
                    " to process-group kill."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "agent_id": {"type": "string"},
                        "graceful": {"type": "boolean", "default": True},
                        "grace_seconds": {"type": "integer", "default": 10},
                    },
                    "required": ["agent_id"],
                },
            ),
            mcp_types.Tool(
                name="interrupt_session",
                description=(
                    "Send Ctrl+C to the CC pane of agent_id."
                    " Phase C contract: routes to CC pane only, NEVER exec pane."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {"agent_id": {"type": "string"}},
                    "required": ["agent_id"],
                },
            ),
            mcp_types.Tool(
                name="compact_session",
                description=(
                    "Send /compact send-keys to agent_id's CC pane with"
                    " #SEND-KEYS <window-name> tag invariant"
                    " (CR-D item 3; Sentinel coexistence)."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {"agent_id": {"type": "string"}},
                    "required": ["agent_id"],
                },
            ),
            mcp_types.Tool(
                name="yield_session",
                description=(
                    "Primary-auth voluntary yield: transfers primary_lock from"
                    " caller to to_agent_id. Caller MUST be current primary"
                    " (auth derived from request X-Artemis-Token)."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "from_agent_id": {"type": "string"},
                        "to_agent_id": {"type": "string"},
                    },
                    "required": ["from_agent_id", "to_agent_id"],
                },
            ),
            # Phase 6 — artemis_bash: bash execution for managed sessions
            mcp_types.Tool(
                name="artemis_bash",
                description=(
                    "Run a shell command in the managed session. Output ≤1000 chars"
                    " with no newlines returns inline; larger/multiline output is written"
                    " to ~/.artemis/bash-handoffs/<id>.txt and recalled via the Read tool"
                    " (offset/limit for partial reads). Use filter= to pre-process output"
                    " before the size check. no_trim=true returns raw output regardless"
                    " of size. Heavy build commands queue at cap-2 and return"
                    " {queued,queue_id,position} — use artemis_query_bash to poll."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Shell command to run"},
                        "timeout": {
                            "type": "number",
                            "description": "Timeout in milliseconds (default 120000)",
                        },
                        "description": {
                            "type": "string",
                            "description": "Human-readable intent (for audit log)",
                        },
                        "filter": {
                            "type": "string",
                            "description": "Named filter to apply before size check",
                        },
                        "no_trim": {
                            "type": "boolean",
                            "description": "Return raw output without handoff (default false)",
                        },
                    },
                    "required": ["command"],
                },
            ),
            mcp_types.Tool(
                name="artemis_cancel_bash",
                description=(
                    "Cancel a queued or running heavy bash command by queue_id."
                    " Queued commands are removed; running commands receive SIGTERM"
                    " then SIGKILL after 5s."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "queue_id": {"type": "string", "description": "queue_id from artemis_bash"},
                    },
                    "required": ["queue_id"],
                },
            ),
            mcp_types.Tool(
                name="artemis_query_bash",
                description="Query the status of a queued or running heavy bash command.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "queue_id": {"type": "string", "description": "queue_id from artemis_bash"},
                    },
                    "required": ["queue_id"],
                },
            ),
            # Phase 4 — Sentinel status + foundation baseline management
            mcp_types.Tool(
                name="artemis_argus_status",
                description=(
                    "Return per-role Sentinel state snapshot: last action per role, "
                    "cycle count, foundation mismatch files, etc. "
                    "Optional session filter: '#session-name' to scope the response."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "session": {
                            "type": "string",
                            "description": "Session name filter (optional, e.g. '#tl-argus')",
                        },
                    },
                },
            ),
            mcp_types.Tool(
                name="artemis_foundation_baseline_add",
                description=(
                    "Add a file path to foundation integrity tracking. "
                    "Computes and stores the current SHA256 hash."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Absolute file path to track"},
                    },
                    "required": ["path"],
                },
            ),
            mcp_types.Tool(
                name="artemis_foundation_baseline_update",
                description=(
                    "Re-ground stored hash(es) from current on-disk state. "
                    "If path is omitted, updates ALL tracked baselines (ergonomic default)."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path to update (omit to update all tracked files)",
                        },
                    },
                },
            ),
            mcp_types.Tool(
                name="artemis_foundation_baseline_remove",
                description="Stop tracking a file path in foundation integrity checks.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path to stop tracking"},
                    },
                    "required": ["path"],
                },
            ),
            mcp_types.Tool(
                name="artemis_foundation_baseline_list",
                description=(
                    "List all tracked foundation baseline file paths and their stored hashes."
                ),
                inputSchema={"type": "object", "properties": {}},
            ),
            # Phase 7 — crew status tool (caller must be crew lead; ownership via SQL)
            mcp_types.Tool(
                name="artemis_crew_status",
                description=(
                    "Return Mode-1B crew status for the named crew. "
                    "Caller must be the crew lead (parent_id == caller). "
                    "Returns: {mode: '1B', rows: [{agent_id, name, status}]}. "
                    "Use team_membership_argus for a read-only multi-crew view."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "crew_name": {
                            "type": "string",
                            "description": "Name of the crew to query (must be owned by caller)",
                        },
                    },
                    "required": ["crew_name"],
                },
            ),
            # Phase 8 Track-A — lifecycle + scheduling + send-keys tools
            mcp_types.Tool(
                name="artemis_self_wake",
                description=(
                    "Schedule a deferred wake-up message to this session. "
                    "Convenience wrapper: schedules message to #self at the given timer."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "timer": {
                            "type": "string",
                            "description": "Relative ('30m', '1h', '2h30m') or ISO-8601 datetime",
                        },
                        "message": {
                            "type": "string",
                            "description": "Optional message text (default: 'wake')",
                        },
                    },
                    "required": ["timer"],
                },
            ),
            mcp_types.Tool(
                name="artemis_schedule_message",
                description=(
                    "Schedule a one-shot deferred message to any T1-allowed recipient. "
                    "Returns {schedule_id, fires_at}."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "timer": {
                            "type": "string",
                            "description": "Relative ('30m', '1h') or ISO-8601 datetime",
                        },
                        "recipient": {
                            "type": "string",
                            "description": "T1 #-prefixed address (e.g. '#self', '#parent')",
                        },
                        "message": {
                            "type": "string",
                            "description": "Message content (optional; default: 'wake')",
                        },
                    },
                    "required": ["timer", "recipient"],
                },
            ),
            mcp_types.Tool(
                name="artemis_view_scheduled",
                description=(
                    "List this session's pending scheduled messages (caller-scoped). "
                    "Returns only schedules created by the calling session."
                ),
                inputSchema={"type": "object", "properties": {}},
            ),
            mcp_types.Tool(
                name="artemis_cancel_schedule",
                description=(
                    "Cancel a pending scheduled message owned by this session. "
                    "Ownership violation raises RejectError. "
                    "Already-fired or unknown schedule returns informational error."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "schedule_id": {
                            "type": "string",
                            "description": "schedule_id returned by artemis_schedule_message",
                        },
                    },
                    "required": ["schedule_id"],
                },
            ),
            mcp_types.Tool(
                name="artemis_relaunch",
                description=(
                    "Relaunch a session. target=None → self-relaunch. "
                    "Authority via lifecycle predicate: self/ancestor/primary allowed; "
                    "peer/descendant denied. Primary self-relaunch calls "
                    "primary_self_relaunch (Track-B)."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "target": {
                            "type": "string",
                            "description": "Agent ID to relaunch (omit for self-relaunch)",
                        },
                    },
                },
            ),
            mcp_types.Tool(
                name="artemis_close",
                description=(
                    "Close a session: cancel pending scheduled messages (LC-T34) then "
                    "SIGKILL the process tree. target=None → close self. "
                    "Authority via lifecycle predicate; primary may close any orphan."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "target": {
                            "type": "string",
                            "description": "Agent ID to close (omit for self)",
                        },
                    },
                },
            ),
            mcp_types.Tool(
                name="artemis_send_keys",
                description=(
                    "Send literal keys to a target session's tmux pane. "
                    "Payload must be ≤300 chars with no newlines/CR (shared validator). "
                    "Informational RejectError on violation — no auto-handoff. "
                    "Use hermes_message for large content."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "target_session_id": {
                            "type": "string",
                            "description": "Agent ID of the target session",
                        },
                        "payload": {
                            "type": "string",
                            "description": "Literal key sequence to send (≤300 chars, no CR)",
                        },
                    },
                    "required": ["target_session_id", "payload"],
                },
            ),
            # Phase 1 — born-correct artemis_ name
            mcp_types.Tool(
                name="artemis_config_reload",
                description=(
                    "Re-read all per-subsystem config files (sentinel.yaml, budget.yaml,"
                    " bash.yaml, event-bus.yaml) without a daemon restart. Returns the"
                    " freshly resolved config for all subsystems."
                ),
                inputSchema={"type": "object", "properties": {}},
            ),
        ]
        # Phase F: include plugin-contributed prefixed tools
        if aggregator is not None:
            static_tools.extend(aggregator.list_prefixed_tools())
        return static_tools

    @mcp.call_tool()
    async def _call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> dict[str, Any]:
        args = arguments or {}

        # Phase F: aggregator dispatch for prefixed plugin tools
        if aggregator is not None and aggregator.is_prefixed_tool_name(name):
            caller_context: CallerContext = {
                "caller_session_id": "<unknown>",
                "caller_role": _resolve_caller_role(_caller_agent_id_var.get()),
                "target_plugin_id": name.partition(PLUGIN_TOOL_NAME_PREFIX_SEP)[0],
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            return await aggregator.dispatch_tool_call(name, args, caller_context)

        if name == "run_command":
            session_id: str = args["session_id"]
            command: str = args["command"]
            timeout: float | None = args.get("timeout")
            pending = await exec_queue.enqueue(session_id, command, timeout=timeout)
            await emit_event("command_started", {
                "session_id": session_id,
                "cmd_id": pending.cmd_id,
                "command": command,
            })
            try:
                result = await pending.future
            except asyncio.CancelledError:
                await emit_event("command_canceled", {
                    "session_id": session_id,
                    "cmd_id": pending.cmd_id,
                })
                raise
            prev = _prev_env_hash.get(session_id)
            if prev is not None and prev != result.env_hash:
                await emit_event("session_env_changed", {
                    "session_id": session_id,
                    "prev_env_hash": prev,
                    "new_env_hash": result.env_hash,
                })
            _prev_env_hash[session_id] = result.env_hash
            await emit_event("command_completed", {
                "session_id": session_id,
                "cmd_id": result.cmd_id,
                "exit_code": result.exit_code,
                "pwd": result.pwd,
                "env_hash": result.env_hash,
                "truncated": result.truncated,
                "total_lines": result.total_lines,
            })
            return {
                "cmd_id": result.cmd_id,
                "stdout": result.stdout,
                "exit_code": result.exit_code,
                "pwd": result.pwd,
                "env_hash": result.env_hash,
                "truncated": result.truncated,
                "total_lines": result.total_lines,
            }

        if name == "cancel_command":
            cmd_id: str = args["cmd_id"]
            cancelled = await exec_queue.cancel(cmd_id)
            return {"cancelled": cancelled, "cmd_id": cmd_id}

        if name == "tail_command":
            cmd_id = args["cmd_id"]
            lines: int = int(args.get("lines", 500))
            tail = exec_output.tail_command(cmd_id, lines=lines)
            return {"cmd_id": cmd_id, "content": tail, "lines_requested": lines}

        # Phase D lifecycle tool dispatch
        if name == "close_session":
            from artemis.lifecycle.close import AsyncAuditWriter, close_session  # noqa: PLC0415
            _db = await get_db()
            try:
                result = await close_session(
                    args["agent_id"],
                    graceful=bool(args.get("graceful", True)),
                    grace_seconds=int(args.get("grace_seconds", 10)),
                    audit_writer=AsyncAuditWriter(_db),
                )
                return {
                    "ok": True,
                    "agent_id": result.agent_id,
                    "mode": result.mode,
                    "exit_path": result.exit_path,
                    "close_ts": result.close_ts,
                }
            except (ValueError, RuntimeError) as exc:
                return {"ok": False, "error": str(exc)}

        if name == "interrupt_session":
            from artemis.lifecycle.close import AsyncAuditWriter  # noqa: PLC0415
            from artemis.lifecycle.interrupt import interrupt_session  # noqa: PLC0415
            _db = await get_db()
            try:
                result = await interrupt_session(
                    args["agent_id"],
                    audit_writer=AsyncAuditWriter(_db),
                )
                return {
                    "ok": True,
                    "agent_id": result.agent_id,
                    "cc_pane": result.cc_pane,
                    "interrupted_ts": result.interrupted_ts,
                }
            except (ValueError, RuntimeError) as exc:
                return {"ok": False, "error": str(exc)}

        if name == "compact_session":
            from artemis.lifecycle.close import AsyncAuditWriter  # noqa: PLC0415
            from artemis.lifecycle.compact import CompactTargetError, compact_session  # noqa: PLC0415
            _db = await get_db()
            try:
                result = await compact_session(
                    args["agent_id"],
                    audit_writer=AsyncAuditWriter(_db),
                )
                return {
                    "ok": True,
                    "agent_id": result.agent_id,
                    "window_name": result.window_name,
                    "send_keys_tag": result.send_keys_tag,
                    "compact_ts": result.compact_ts,
                }
            except CompactTargetError as exc:
                return {"ok": False, "error": str(exc)}

        if name == "yield_session":
            # Auth: contextvar carries the agent_id resolved by XArtemisTokenAuthMiddleware
            # from the X-Artemis-Token header at SSE connection time. Look up session UUID
            # so yield_session can verify caller == primary_agent_id via sessions row.
            from artemis.lifecycle.close import AsyncAuditWriter  # noqa: PLC0415
            from artemis.lifecycle.yield_reclaim import (  # noqa: PLC0415
                PrimaryAuthRequired,
                yield_session,
            )
            _db = await get_db()
            _caller_agent_id = _caller_agent_id_var.get()
            _sess_row = await _db.fetch_one(
                "SELECT id FROM sessions WHERE agent_id = ? AND status = 'active' LIMIT 1",
                (_caller_agent_id,),
            )
            _caller_session_id = str(_sess_row[0]) if _sess_row is not None else "<unknown>"
            _caller_ctx: CallerContext = {
                "caller_session_id": _caller_session_id,
                "caller_role": _resolve_caller_role(_caller_agent_id),
                "target_plugin_id": "",
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            try:
                result = await yield_session(
                    args["from_agent_id"],
                    args["to_agent_id"],
                    caller_context=_caller_ctx,
                    audit_writer=AsyncAuditWriter(_db),
                )
                return {
                    "ok": True,
                    "from_agent_id": result.from_agent_id,
                    "to_agent_id": result.to_agent_id,
                    "yield_ts": result.yield_ts,
                }
            except PrimaryAuthRequired as exc:
                return {"ok": False, "error": str(exc)}

        if name == "artemis_config_reload":
            from artemis.config import reload_all  # noqa: PLC0415
            from artemis.exec.bash_handler import reload_filters  # noqa: PLC0415
            resolved = reload_all()
            reload_filters()
            return {
                "ok": True,
                "reloaded_subsystems": list(resolved.keys()),
                "config": resolved,
            }

        if name == "artemis_bash":
            from artemis.exec.bash_handler import handle_artemis_bash  # noqa: PLC0415
            _caller_id = _caller_agent_id_var.get()
            _db = await get_db()
            _sess_row = await _db.fetch_one(
                "SELECT id FROM sessions WHERE agent_id = ? AND status = 'active' LIMIT 1",
                (_caller_id,),
            )
            if _sess_row is None:
                return {"ok": False, "error": f"No active session for agent {_caller_id!r}"}
            _session_id = str(_sess_row[0])
            return await handle_artemis_bash(
                session_id=_session_id,
                command=str(args["command"]),
                timeout_ms=int(args.get("timeout", 120_000)),
                description=str(args.get("description", "")),
                filter_name=args.get("filter") or None,
                no_trim=bool(args.get("no_trim", False)),
            )

        if name == "artemis_cancel_bash":
            from artemis.exec.bash_handler import handle_artemis_cancel_bash  # noqa: PLC0415
            return await handle_artemis_cancel_bash(str(args["queue_id"]))

        if name == "artemis_query_bash":
            from artemis.exec.bash_handler import handle_artemis_query_bash  # noqa: PLC0415
            return await handle_artemis_query_bash(str(args["queue_id"]))

        # Phase 4 — Sentinel status + foundation baseline tools
        if name == "artemis_argus_status":
            from artemis.sentinel._tools import artemis_argus_status  # noqa: PLC0415
            if _sentinel_monitor is None:
                raise RejectError(
                    reason="sentinel_not_initialized",
                    human_message="Sentinel monitor not initialized",
                    correction_hint="Daemon startup did not complete — check lifespan logs",
                )
            return await artemis_argus_status(args.get("session"), _sentinel_monitor)

        if name == "artemis_foundation_baseline_add":
            from artemis.sentinel._tools import foundation_baseline_add  # noqa: PLC0415
            _fdb = await get_db()
            return await foundation_baseline_add(str(args["path"]), _fdb)

        if name == "artemis_foundation_baseline_update":
            from artemis.sentinel._tools import foundation_baseline_update  # noqa: PLC0415
            _fdb = await get_db()
            return await foundation_baseline_update(args.get("path"), _fdb)

        if name == "artemis_foundation_baseline_remove":
            from artemis.sentinel._tools import foundation_baseline_remove  # noqa: PLC0415
            _fdb = await get_db()
            return await foundation_baseline_remove(str(args["path"]), _fdb)

        if name == "artemis_foundation_baseline_list":
            from artemis.sentinel._tools import foundation_baseline_list  # noqa: PLC0415
            _fdb = await get_db()
            return await foundation_baseline_list(_fdb)

        # Phase 7 — artemis_crew_status: gate check + ownership-SQL in tool body
        if name == "artemis_crew_status":
            from artemis.daemon import server as _server_mod  # noqa: PLC0415
            from artemis.daemon.mcp_resources_phase7 import (  # noqa: PLC0415
                artemis_crew_status as _crew_status,
            )
            from artemis.permissions.denial import (  # noqa: PLC0415
                PermissionDenied,
                format_denial_error,
            )
            _gate = _server_mod.get_router_gate()
            _ctx7 = _caller_context_var.get()
            _caller_a_id = _ctx7.agent_id if _ctx7 is not None else _caller_agent_id_var.get()
            _p7c_ctx: CallerContext = {
                "caller_session_id": (_ctx7.session_id if _ctx7 is not None else "<unknown>"),
                "caller_role": _resolve_caller_role(_caller_a_id),
                "target_plugin_id": "",
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            if not _gate.check(_p7c_ctx, "artemis_crew_status"):
                _denial = PermissionDenied(
                    sub_code="ACTION_REQUIRES_ANCESTOR_OR_PRIMARY",
                    message="artemis_crew_status: action permission denied",
                    caller_session_id=_p7c_ctx["caller_session_id"],
                    target_agent_id="",
                    op_name="artemis_crew_status",
                    rule_class="action",
                )
                return format_denial_error(_denial)
            return _crew_status(str(args["crew_name"]), _caller_a_id)

        # Phase 8 Track-A — lifecycle + scheduling + send-keys tools
        if name in (
            "artemis_self_wake",
            "artemis_schedule_message",
            "artemis_view_scheduled",
            "artemis_cancel_schedule",
            "artemis_relaunch",
            "artemis_close",
            "artemis_send_keys",
        ):
            from artemis.daemon import server as _server_mod  # noqa: PLC0415
            from artemis.daemon.mcp_tools_phase8 import (  # noqa: PLC0415
                handle_artemis_cancel_schedule,
                handle_artemis_close,
                handle_artemis_relaunch,
                handle_artemis_schedule_message,
                handle_artemis_self_wake,
                handle_artemis_send_keys,
                handle_artemis_view_scheduled,
            )
            from artemis.permissions.denial import (  # noqa: PLC0415
                PermissionDenied,
                format_denial_error,
            )

            _gate8 = _server_mod.get_router_gate()
            _ctx8 = _caller_context_var.get()
            _caller8_aid = _ctx8.agent_id if _ctx8 is not None else _caller_agent_id_var.get()
            _caller8_sid = _ctx8.session_id if _ctx8 is not None else "<unknown>"
            _p8_ctx: CallerContext = {
                "caller_session_id": _caller8_sid,
                "caller_role": _resolve_caller_role(_caller8_aid),
                "target_plugin_id": "",
                "issued_at": time.time(),
                "hmac_signature": "",
            }

            # Sub-code + rule_class per OP_RULE_REGISTRY for denial envelope
            _P8_DENIAL: dict[str, tuple[str, str]] = {
                "artemis_self_wake": ("ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
                "artemis_schedule_message": ("ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
                "artemis_view_scheduled": ("READ_NOT_PERMITTED", "read"),
                "artemis_cancel_schedule": ("ERRAND_REQUIRES_DIRECT_PARENT_OR_PRIMARY", "errand"),
                "artemis_relaunch": ("PEER_LIFECYCLE_DENIED", "action"),
                "artemis_close": ("PEER_LIFECYCLE_DENIED", "action"),
                "artemis_send_keys": ("ACTION_REQUIRES_ANCESTOR_OR_PRIMARY", "action"),
            }

            if not _gate8.check(_p8_ctx, name):
                _p8_sub, _p8_cls = _P8_DENIAL[name]
                _p8_denial = PermissionDenied(
                    sub_code=_p8_sub,  # type: ignore[arg-type]
                    message=f"{name}: permission denied",
                    caller_session_id=_p8_ctx["caller_session_id"],
                    target_agent_id="",
                    op_name=name,
                    rule_class=_p8_cls,  # type: ignore[arg-type]
                )
                return format_denial_error(_p8_denial)

            _p8_db = await get_db()

            if name == "artemis_self_wake":
                return await handle_artemis_self_wake(_p8_db, _caller8_aid, args)
            if name == "artemis_schedule_message":
                return await handle_artemis_schedule_message(_p8_db, _caller8_aid, args)
            if name == "artemis_view_scheduled":
                return await handle_artemis_view_scheduled(_p8_db, _caller8_aid, args)
            if name == "artemis_cancel_schedule":
                return await handle_artemis_cancel_schedule(_p8_db, _caller8_aid, args)
            if name == "artemis_relaunch":
                return await handle_artemis_relaunch(
                    _p8_db, _caller8_aid, _caller8_sid, args
                )
            if name == "artemis_close":
                return await handle_artemis_close(_p8_db, _caller8_aid, args)
            if name == "artemis_send_keys":
                return await handle_artemis_send_keys(_p8_db, _caller8_aid, args)

        raise ValueError(f"Unknown tool: {name}")

    # ------------------------------------------------------------------
    # Phase C MCP resources: full_output + background_procs
    # ------------------------------------------------------------------

    @mcp.list_resource_templates()
    async def _list_resource_templates() -> list[mcp_types.ResourceTemplate]:
        static_templates = [
            mcp_types.ResourceTemplate(
                uriTemplate="mcp://commands/{id}/full_output",
                name="Command full output",
                description="Complete stdout for a completed command (no 500-line truncation)",
                mimeType="text/plain",
            ),
            mcp_types.ResourceTemplate(
                uriTemplate="mcp://sessions/{id}/background_procs",
                name="Session background processes",
                description="Background processes tracked for a session (pgrep --parent)",
                mimeType="application/json",
            ),
            # Phase E: inbox state resource — gated by RouterGate.check()
            mcp_types.ResourceTemplate(
                uriTemplate="mcp://sessions/{agent_id}/inbox",
                name="Agent inbox state",
                description=(
                    "Hermes inbox state for an agent: unread count, "
                    "last_sent_at, last_read_at, recent_msg_ids. "
                    "Gated by Phase E cross-session read permission."
                ),
                mimeType="application/json",
            ),
        ]
        # Phase F: include plugin-contributed prefixed resources as templates
        if aggregator is not None:
            for res in aggregator.list_prefixed_resources():
                static_templates.append(
                    mcp_types.ResourceTemplate(
                        uriTemplate=str(res.uri),
                        name=res.name or "",
                        description=res.description,
                        mimeType=res.mimeType,
                    )
                )
        return static_templates

    # Phase 7: static (non-templated) resources — session_state_argus + team_membership_argus.
    # Listed via list_resources(); gated with reused mcp_resource_sessions_read op_name.
    @mcp.list_resources()
    async def _list_resources() -> list[mcp_types.Resource]:
        return [
            mcp_types.Resource(
                uri=AnyUrl("mcp://artemis/session_state_argus"),  # type: ignore[arg-type]
                name="Session state (Argus)",
                description=(
                    "Role-scoped snapshot: one row per visible session. "
                    "Columns: agent_id, name, role, status, last_active_at, "
                    "ctx_usage_percent, parent_agent_id, spawned_at, "
                    "argus_exemptions, is_primary. "
                    "Visibility cascades by caller role per Phase 7 spec. "
                    "Gated by mcp_resource_sessions_read."
                ),
                mimeType="application/json",
            ),
            mcp_types.Resource(
                uri=AnyUrl("mcp://artemis/team_membership_argus"),  # type: ignore[arg-type]
                name="Team membership (Argus)",
                description=(
                    "Crew membership snapshot. Mode 1A (≥2 crews led): nested members. "
                    "Mode 1B (1 crew led): flat crewmate list. "
                    "Mode 2 (caller is crewmate): own crew with lead/member roles. "
                    "Gated by mcp_resource_sessions_read."
                ),
                mimeType="application/json",
            ),
        ]

    @mcp.read_resource()
    async def _read_resource(uri: AnyUrl) -> Iterable[ReadResourceContents]:
        uri_str = str(uri)

        # Phase F: route prefixed plugin resource URIs through aggregator
        if aggregator is not None and aggregator.is_prefixed_resource_uri(uri_str):
            unprefixed = _unprefix_resource_uri(uri_str)
            if unprefixed is not None:
                plugin_id, path = unprefixed
                session = aggregator._sessions.get(plugin_id)
                if session is not None:
                    result = await session.read_resource(AnyUrl(path))
                    return result.contents  # type: ignore[return-value]
            raise ValueError(f"Plugin resource unavailable: {uri_str!r}")

        m = re.match(r"mcp://commands/([^/]+)/full_output$", uri_str)
        if m:
            full = exec_output.mcp_full_output_resource(m.group(1))
            return [ReadResourceContents(content=full, mime_type="text/plain")]
        m = re.match(r"mcp://sessions/([^/]+)/background_procs$", uri_str)
        if m:
            procs = exec_bg_procs.get_background_procs(m.group(1))
            payload = json.dumps([
                {"pid": p.pid, "start_time": p.start_time, "cmd_summary": p.cmd_summary}
                for p in procs
            ])
            return [ReadResourceContents(content=payload, mime_type="application/json")]

        # Phase E: inbox state resource — gated by RouterGate.check() with
        # op_name='mcp_resource_sessions_read' (W2 OP_RULE_REGISTRY registration).
        # Lazy import avoids circular dep (server.py imports mcp_server.py).
        m = re.match(r"mcp://sessions/([^/]+)/inbox$", uri_str)
        if m:
            _agent_id = m.group(1)
            from artemis.daemon import server as _server_mod  # noqa: PLC0415
            from artemis.permissions.denial import (  # noqa: PLC0415
                PermissionDenied,
                format_denial_error,
            )
            _gate = _server_mod.get_router_gate()
            _inbox = _server_mod.get_inbox_state()
            _caller_ctx: CallerContext = {
                "caller_session_id": "<unknown>",
                "caller_role": _resolve_caller_role(_caller_agent_id_var.get()),
                "target_plugin_id": "",
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            if not _gate.check(_caller_ctx, "mcp_resource_sessions_read"):
                _denial = PermissionDenied(
                    sub_code="READ_NOT_PERMITTED",
                    message=(
                        f"mcp://sessions/{_agent_id}/inbox: "
                        "read permission denied"
                    ),
                    caller_session_id=_caller_ctx["caller_session_id"],
                    target_agent_id=_agent_id,
                    op_name="mcp_resource_sessions_read",
                    rule_class="read",
                )
                return [
                    ReadResourceContents(
                        content=json.dumps(format_denial_error(_denial)),
                        mime_type="application/json",
                    )
                ]
            _state = _inbox.get_state(_agent_id)
            return [
                ReadResourceContents(
                    content=json.dumps(_state),
                    mime_type="application/json",
                )
            ]

        # Phase 7: session_state_argus + team_membership_argus.
        # Both reuse mcp_resource_sessions_read op_name (no rules.py touch).
        # Lazy import to avoid circular dep (server.py imports mcp_server.py).
        if uri_str in (
            "mcp://artemis/session_state_argus",
            "mcp://artemis/team_membership_argus",
        ):
            from artemis.daemon import server as _server_mod  # noqa: PLC0415
            from artemis.daemon.mcp_resources_phase7 import (  # noqa: PLC0415
                read_session_state_argus,
                read_team_membership_argus,
            )
            from artemis.permissions.denial import (  # noqa: PLC0415
                PermissionDenied,
                format_denial_error,
            )
            _gate = _server_mod.get_router_gate()
            _ctx7 = _caller_context_var.get()
            _caller_a_id = _ctx7.agent_id if _ctx7 is not None else _caller_agent_id_var.get()
            _p7_caller_ctx: CallerContext = {
                "caller_session_id": (_ctx7.session_id if _ctx7 is not None else "<unknown>"),
                "caller_role": _resolve_caller_role(_caller_a_id),
                "target_plugin_id": "",
                "issued_at": time.time(),
                "hmac_signature": "",
            }
            if not _gate.check(_p7_caller_ctx, "mcp_resource_sessions_read"):
                _p7_denial = PermissionDenied(
                    sub_code="READ_NOT_PERMITTED",
                    message=f"{uri_str}: read permission denied",
                    caller_session_id=_p7_caller_ctx["caller_session_id"],
                    target_agent_id="",
                    op_name="mcp_resource_sessions_read",
                    rule_class="read",
                )
                return [
                    ReadResourceContents(
                        content=json.dumps(format_denial_error(_p7_denial)),
                        mime_type="application/json",
                    )
                ]
            _p7_db = await get_db()
            if uri_str == "mcp://artemis/session_state_argus":
                _rows = await read_session_state_argus(_p7_db, _caller_a_id)
                return [
                    ReadResourceContents(
                        content=json.dumps(_rows),
                        mime_type="application/json",
                    )
                ]
            # team_membership_argus — sync crews.db call
            _membership = read_team_membership_argus(_caller_a_id)
            return [
                ReadResourceContents(
                    content=json.dumps(_membership),
                    mime_type="application/json",
                )
            ]

        raise ValueError(f"Unknown resource URI: {uri_str}")

    async def handle_sse(request: Request) -> Response:
        # Phase D: bind the auth-resolved agent_id to a contextvar so _call_tool
        # handlers can read it without direct request access. XArtemisTokenAuthMiddleware
        # sets request.state.argus_agent_id before handle_sse is invoked; all tool
        # calls within this SSE connection inherit the same context snapshot.
        _agent_id = getattr(request.state, "argus_agent_id", "<unknown>")
        _role = _resolve_caller_role(_agent_id)
        # II.7 W2: extend single-field var to full (agent_id, role, session_id) triple.
        # session_id resolved from sessions.id for audit row join-key (W4 consumes).
        _db = await get_db()
        _sess_row = await _db.fetch_one(
            "SELECT id FROM sessions WHERE agent_id = ? AND status = 'active' LIMIT 1",
            (_agent_id,),
        )
        _session_id = str(_sess_row[0]) if _sess_row is not None else _agent_id
        _ctx = _CallerContext(agent_id=_agent_id, role=_role, session_id=_session_id)
        _ctx_tok = _caller_context_var.set(_ctx)
        _tok = _caller_agent_id_var.set(_agent_id)
        try:
            async with sse.connect_sse(
                request.scope, request.receive, request._send
            ) as streams:
                await mcp.run(
                    streams[0], streams[1], mcp.create_initialization_options()
                )
        finally:
            _caller_agent_id_var.reset(_tok)
            _caller_context_var.reset(_ctx_tok)
        return Response()

    app = Starlette(
        routes=[
            Route("/sse", endpoint=handle_sse),
            Mount("/messages/", app=sse.handle_post_message),
        ],
    )
    app.add_middleware(XArtemisTokenAuthMiddleware)
    return app
