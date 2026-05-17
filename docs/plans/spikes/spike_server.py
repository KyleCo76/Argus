"""
Phase A Spike: MCP-over-HTTP test server for GitHub #28293 header-drop verification.

Requires: mcp, starlette, uvicorn
Binds to TCP-localhost only (127.0.0.1).

Usage:
    SPIKE_TEST_TOKEN=mytoken python3 spike_server.py

The server logs header presence/absence on every incoming request so we can
verify whether CC forwards X-Argus-Token on POST requests after the initial
SSE handshake.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import mcp.types as types
import uvicorn
from mcp.server.lowlevel import Server
from mcp.server.sse import SseServerTransport
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("spike-server")

EXPECTED_TOKEN = os.environ.get("SPIKE_TEST_TOKEN", "test-token-default")
REQUEST_LOG: list[dict[str, Any]] = []


# ---------------------------------------------------------------------------
# Request logging middleware
# ---------------------------------------------------------------------------
class HeaderAuditMiddleware(BaseHTTPMiddleware):
    """Log every incoming request's headers for post-run analysis."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        token_header = request.headers.get("x-argus-token")
        has_token = token_header is not None
        token_match = token_header == EXPECTED_TOKEN if has_token else False

        entry: dict[str, Any] = {
            "seq": len(REQUEST_LOG) + 1,
            "ts": time.time(),
            "method": request.method,
            "path": request.url.path,
            "has_x_argus_token": has_token,
            "token_match": token_match,
            "all_headers": dict(request.headers),
        }
        REQUEST_LOG.append(entry)

        if has_token:
            log.info(
                "REQ #%d %s %s | X-Argus-Token: PRESENT (match=%s)",
                entry["seq"],
                request.method,
                request.url.path,
                token_match,
            )
        else:
            log.warning(
                "REQ #%d %s %s | X-Argus-Token: ABSENT",
                entry["seq"],
                request.method,
                request.url.path,
            )

        response = await call_next(request)
        return response


# ---------------------------------------------------------------------------
# MCP server + tools
# ---------------------------------------------------------------------------
mcp_server = Server("argus-spike-server")


@mcp_server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="ping",
            description="Returns pong. Used to drive repeated POST requests in the spike.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="get_request_log",
            description="Returns the server-side request log as JSON.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        types.Tool(
            name="echo",
            description="Echoes the input string.",
            inputSchema={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        ),
    ]


@mcp_server.call_tool()
async def call_tool(
    name: str, arguments: dict[str, Any]
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    if name == "ping":
        return [types.TextContent(type="text", text="pong")]
    elif name == "get_request_log":
        summary = {
            "total_requests": len(REQUEST_LOG),
            "requests": [
                {
                    "seq": r["seq"],
                    "method": r["method"],
                    "path": r["path"],
                    "has_x_argus_token": r["has_x_argus_token"],
                    "token_match": r["token_match"],
                }
                for r in REQUEST_LOG
            ],
        }
        return [types.TextContent(type="text", text=json.dumps(summary, indent=2))]
    elif name == "echo":
        return [types.TextContent(type="text", text=arguments.get("text", ""))]
    else:
        raise ValueError(f"Unknown tool: {name}")


# ---------------------------------------------------------------------------
# SSE transport + ASGI app
# ---------------------------------------------------------------------------
sse_transport = SseServerTransport("/messages/")


async def handle_sse(request: Request) -> Response:
    async with sse_transport.connect_sse(
        request.scope, request.receive, request._send
    ) as streams:
        await mcp_server.run(
            streams[0], streams[1], mcp_server.create_initialization_options()
        )
    return Response()


@asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncIterator[None]:
    log.info(
        "Spike server started. Expected token: %s", EXPECTED_TOKEN[:4] + "****"
    )
    yield
    # Print final summary on shutdown
    log.info("=== FINAL REQUEST LOG SUMMARY ===")
    post_reqs = [r for r in REQUEST_LOG if r["method"] == "POST"]
    get_reqs = [r for r in REQUEST_LOG if r["method"] == "GET"]
    log.info(
        "Total requests: %d (GET: %d, POST: %d)",
        len(REQUEST_LOG), len(get_reqs), len(post_reqs),
    )
    token_present = [r for r in REQUEST_LOG if r["has_x_argus_token"]]
    token_absent = [r for r in REQUEST_LOG if not r["has_x_argus_token"]]
    log.info("X-Argus-Token present: %d | absent: %d", len(token_present), len(token_absent))
    log.info("=== END SUMMARY ===")


app = Starlette(
    debug=False,
    lifespan=lifespan,
    routes=[
        Route("/sse", endpoint=handle_sse),
        Mount("/messages/", app=sse_transport.handle_post_message),
    ],
)
app.add_middleware(HeaderAuditMiddleware)


if __name__ == "__main__":
    port = int(os.environ.get("SPIKE_PORT", "18765"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
