"""Workforce plugin lifecycle entry for Argus Phase H.

Exports create_plugin() for Phase F aggregator pickup. Registers MCP tool
stubs (W2 deliverable), event subscription stubs (W3 deliverable), and hook
contribution placeholder (W4 deliverable).
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any

import anyio
import mcp.types as mcp_types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from argus.hermes.admin_socket_client import ADMIN_ENDPOINT
from argus.plugin.manifest import load_manifest
from argus.plugin.state_machine import PluginState

_log = logging.getLogger(__name__)

_MANIFEST_PATH = Path(__file__).parent / "argus-plugin.toml"
_PLUGIN_NAME = "workforce"

_TOOL_STUBS: list[mcp_types.Tool] = [
    mcp_types.Tool(
        name="dispatch_errand",
        description="Dispatch a new errand (Phase H W2 stub)",
        inputSchema={"type": "object", "properties": {}},
    ),
    mcp_types.Tool(
        name="kill_errand",
        description="Kill an active errand (Phase H W2 stub)",
        inputSchema={
            "type": "object",
            "properties": {"errand_id": {"type": "string"}},
            "required": ["errand_id"],
        },
    ),
    mcp_types.Tool(
        name="compact_errand",
        description="Compact an errand's context (Phase H W2 stub)",
        inputSchema={
            "type": "object",
            "properties": {"errand_id": {"type": "string"}},
            "required": ["errand_id"],
        },
    ),
]


def _build_server() -> Server:
    """Construct and configure the Workforce MCP Server with stubs registered."""
    srv = Server(_PLUGIN_NAME)

    @srv.list_tools()
    async def _list_tools() -> list[mcp_types.Tool]:
        return list(_TOOL_STUBS)

    @srv.call_tool()
    async def _call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> list[mcp_types.TextContent]:
        raise NotImplementedError(f"Phase H W2 deliverable: {name}")

    @srv.list_resources()
    async def _list_resources() -> list[mcp_types.Resource]:
        return [
            mcp_types.Resource(
                uri="mcp://errands",  # type: ignore[arg-type]
                name="errands",
                description="Active errands list (Phase H W2 stub)",
            )
        ]

    @srv.read_resource()
    async def _read_resource(uri: Any) -> str:
        raise NotImplementedError(f"Phase H W2 deliverable: resource {uri}")

    return srv


async def _probe_hermes() -> bool:
    """ZMQ probe to Hermes admin socket with up to 3 attempts (1 s delay between).

    Endpoint resolved from ORCHESTRATOR_ADMIN_SOCKET env var (set explicitly by
    supervisor._spawn_one()) falling back to the ADMIN_ENDPOINT constant. Retries
    absorb transient unavailability at daemon startup (e.g. Hermes socket not yet
    accepting connections when the subprocess first spawns).

    AdminSocketClient Protocol exposes no public is_healthy(); this probe
    uses the public ADMIN_ENDPOINT constant and mirrors _send_admin() from
    AdminSocketClientImpl. Escalation flag raised in bootstrap STATUS_REPORT
    to tl-workforce requesting a canonical health-check API surface.
    """
    import zmq
    import zmq.asyncio  # type: ignore[import-untyped]

    # TODO(v2-cleanup): Replace ZMQ direct probe with AdminSocketClient.is_healthy()
    # once Phase G v2 amendment adds the public Protocol method. Current v1.5 probe
    # answers "is daemon reachable?" — narrower than the sealed "is Phase G consumer
    # healthy?" contract. False-positive window: daemon up + consumer in reconnect-
    # with-backoff. Mitigation: CR-G item 4 verified backoff cycles are short +
    # self-recovering. CR-H item 2 (daemon-down → failed_backoff) verified correct
    # with this probe. See: comms/2026-05-18-tl-workforce-h-w1-aggregate-up-status-
    # report.md §2 for full escalation analysis.
    endpoint: str = os.environ.get("ORCHESTRATOR_ADMIN_SOCKET") or ADMIN_ENDPOINT
    for attempt in range(3):
        if attempt > 0:
            await asyncio.sleep(1.0)
        ctx = zmq.asyncio.Context()
        sock: zmq.asyncio.Socket | None = None
        try:
            sock = ctx.socket(zmq.REQ)
            sock.setsockopt(zmq.LINGER, 0)
            sock.connect(endpoint)
            await sock.send_json({"command": "agent-list"})
            resp = await asyncio.wait_for(sock.recv_json(), timeout=3.0)
            return isinstance(resp, dict)
        except Exception as exc:
            _log.debug("workforce: Hermes probe attempt %d/3 failed: %s", attempt + 1, exc)
        finally:
            if sock is not None:
                try:
                    sock.close(linger=0)
                except Exception:
                    pass
            ctx.destroy(linger=0)
    return False


async def _lifecycle_init() -> PluginState:
    """Drive PENDING → SPAWNING → HEALTHY; FAILED_BACKOFF on hard-dep failure."""
    _log.info("workforce: PENDING — loading manifest")
    try:
        manifest = load_manifest(_MANIFEST_PATH)
        _log.info(
            "workforce: manifest OK (name=%r version=%r)",
            manifest.plugin.name,
            manifest.plugin.version,
        )
    except Exception as exc:
        _log.error("workforce: manifest validation failed — FAILED_BACKOFF: %s", exc)
        return PluginState.FAILED_BACKOFF

    _log.info("workforce: probing Hermes dep at %s", ADMIN_ENDPOINT)
    if not await _probe_hermes():
        _log.error(
            "workforce: Hermes UNHEALTHY (dependencies.required=['hermes'])"
            " — FAILED_BACKOFF per CR-H item 2 hard-dep contract"
        )
        return PluginState.FAILED_BACKOFF

    _log.info("workforce: Hermes healthy — SPAWNING")

    # Event subscription stubs — W3 signals.py replaces with real handlers
    for topic in ("hermes.message_sent", "session_stalled", "session_closed"):
        _log.debug("workforce: stub subscriber for topic %r (W3 deliverable)", topic)

    # Hook contribution placeholder identifier — W4 instructions_injector.py replaces
    _log.debug(
        "workforce: hook_contributions.user_prompt_submit_first_fire="
        "errand-instruction-injector placeholder registered (W4 deliverable)"
    )

    _log.info("workforce: HEALTHY — server ready")
    return PluginState.HEALTHY


def create_plugin() -> Server:
    """Return a configured Workforce MCP Server for Phase F aggregator pickup.

    Called by the supervisor on plugin discovery. Does NOT start the server
    loop; the supervisor spawns the subprocess via manifest.plugin.entrypoint
    and opens a ClientSession to it separately.
    """
    return _build_server()


async def _main() -> None:
    state = await _lifecycle_init()
    if state == PluginState.FAILED_BACKOFF:
        _log.error("workforce: startup aborted — FAILED_BACKOFF")
        return
    srv = _build_server()
    opts = srv.create_initialization_options()
    async with stdio_server() as (read_stream, write_stream):
        await srv.run(read_stream, write_stream, opts)


if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    anyio.run(_main)
