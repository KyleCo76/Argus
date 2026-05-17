"""Argus daemon MCP-over-HTTP server layer.

Wraps mcp.server.lowlevel.Server in Starlette + Uvicorn ASGI.

TCP-localhost only: the app returned by create_mcp_server() must be bound
to 127.0.0.1 (loopback) by the caller. Binding to 0.0.0.0 or any public
interface is not supported and would violate the daemon's security boundary.
"""

from __future__ import annotations

from typing import Any

from mcp.server.lowlevel import Server
from mcp.server.sse import SseServerTransport
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

from argus._interfaces import Database
from argus.daemon.token_issuer import hash_token
from argus.db import get_db


def _extract_token(request: Request) -> str | None:
    """Extract the auth token from the request (v1: X-Argus-Token header).

    v2 extension point: add a token_source config-knob branch to also read from
    request.path_params["session_token"] for URL-path mode (see
    phase-a-url-path-fallback.md Design Point 2). The call site in
    XArgusTokenAuthMiddleware.dispatch() is unchanged — only this function grows.
    """
    return request.headers.get("x-argus-token")


def _auth_error(message: str) -> Response:
    return JSONResponse(
        {"jsonrpc": "2.0", "error": {"code": -32001, "message": message}, "id": None},
        status_code=401,
    )


class XArgusTokenAuthMiddleware(BaseHTTPMiddleware):
    """Per-request auth: validates X-Argus-Token against sessions.token_hash.

    On success: sets request.state.argus_agent_id from sessions.agent_id
    (registry-authoritative; any X-Argus-Agent-Id request header is ignored).
    On failure: returns HTTP 401 + JSON-RPC error body without reaching the handler.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        token = _extract_token(request)
        if token is None:
            return _auth_error("Unauthenticated: missing X-Argus-Token")

        db: Database = await get_db()
        row = await db.fetch_one(
            "SELECT agent_id FROM sessions WHERE token_hash = ? AND status = 'active'",
            (hash_token(token),),
        )
        if row is None:
            return _auth_error("Unauthenticated: invalid X-Argus-Token")

        # X-Argus-Agent-Id header from the client is intentionally ignored.
        # Identity is bound from the registry lookup result only.
        request.state.argus_agent_id = row["agent_id"]
        return await call_next(request)


async def create_mcp_server(daemon_port: int = 8765) -> Starlette:
    """Return the Starlette ASGI app with mcp.server.lowlevel.Server wired in.

    The caller (W4's argus/daemon/server.py at startup) passes the returned
    Starlette app to uvicorn.run(..., host='127.0.0.1', port=daemon_port).
    """
    mcp = Server("argus")
    sse = SseServerTransport("/messages/")

    async def handle_sse(request: Request) -> Response:
        async with sse.connect_sse(
            request.scope, request.receive, request._send
        ) as streams:
            await mcp.run(
                streams[0], streams[1], mcp.create_initialization_options()
            )
        return Response()

    app = Starlette(
        routes=[
            Route("/sse", endpoint=handle_sse),
            Mount("/messages/", app=sse.handle_post_message),
        ],
    )
    app.add_middleware(XArgusTokenAuthMiddleware)
    return app
