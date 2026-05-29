"""Workforce plugin lifecycle entry for Argus Phase H.

Exports create_plugin() for Phase F aggregator pickup. Registers MCP tool
stubs (W2 deliverable), event subscription stubs (W3 deliverable), and hook
contribution placeholder (W4 deliverable).
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import anyio
import mcp.types as mcp_types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from artemis.hermes.admin_socket_client import ADMIN_ENDPOINT, AdminSocketClientImpl
from artemis.plugin.manifest import load_manifest
from artemis.plugin.state_machine import PluginState

_log = logging.getLogger(__name__)

_MANIFEST_PATH = Path(__file__).parent / "artemis-plugin.toml"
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
    """Probes Hermes health via AdminSocketClient.is_healthy() with up to 3 attempts."""
    client = AdminSocketClientImpl()
    await client.start()
    try:
        for _ in range(3):
            await asyncio.sleep(1.0)
            if client.is_healthy():
                return True
        return False
    finally:
        await client.stop()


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
