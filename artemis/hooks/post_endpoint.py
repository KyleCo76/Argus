"""Starlette POST endpoint at /hooks/event.

Receives hook events from managed CC sessions' artemis-*.sh scripts.
X-Artemis-Token validation flows through the shared XArtemisTokenAuthMiddleware
applied at `artemis/daemon/mcp_server.py:96` — by the time this handler runs,
`request.state.argus_agent_id` is registry-authoritative. The handler
explicitly does NOT read X-Artemis-Agent-Id from request headers.

Events are validated via the `_HookEventPayload` Pydantic model and
forwarded onto a module-level bounded asyncio.Queue. State-Observer
(Phase B/W5) registers a consumer; until then events drop silently with
WARN log on queue full. CC operations are NEVER blocked by hook
persistence (asymmetric criticality).

Inviolable #3 enforcement: identity binding from request.state, never
from client headers. Inviolable #4 enforcement: event_type Literal
narrows to the 6 sealed CC hook event keys.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

_log = logging.getLogger(__name__)


HookEventType = Literal[
    "PreToolUse",
    "PostToolUse",
    "Stop",
    "UserPromptSubmit",
    "Notification",
    "TodoWrite",
]


_HOOK_EVENT_QUEUE_MAXSIZE: int = 1000
_hook_event_queue: asyncio.Queue[HookEvent] | None = None


def get_hook_event_queue() -> asyncio.Queue[HookEvent]:
    """Module-level singleton; lazily created on first access. State-Observer
    (B/W5) imports this to register a consumer."""
    global _hook_event_queue
    if _hook_event_queue is None:
        _hook_event_queue = asyncio.Queue(maxsize=_HOOK_EVENT_QUEUE_MAXSIZE)
    return _hook_event_queue


class _HookEventPayload(BaseModel):
    """Client-side payload schema. agent_id is set by handler from
    request.state.argus_agent_id (registry-authoritative; inviolable #3).
    Client requests with an agent_id field are rejected by extra='forbid'."""

    model_config = ConfigDict(strict=True, extra="forbid")
    event_type: HookEventType
    pane_tty: str
    observed_at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class HookEvent:
    """Validated hook event with agent_id bound from registry."""

    event_type: HookEventType
    agent_id: str
    pane_tty: str
    observed_at: datetime
    payload: dict[str, Any]


async def _hook_event_handler(request: Request) -> Response:
    """POST /hooks/event handler. Middleware has already validated X-Artemis-Token
    and bound request.state.argus_agent_id."""
    try:
        raw_body = await request.body()
    except Exception:
        return JSONResponse({"error": "invalid_json"}, status_code=400)

    # Validate from raw JSON bytes via model_validate_json — NOT
    # request.json()+model_validate(dict). With strict=True, dict-validation
    # rejects the ISO-8601 string for `observed_at` (strict requires a native
    # datetime, which JSON cannot carry); JSON-mode parsing accepts the ISO-8601
    # string while still enforcing every other strict/extra='forbid' constraint
    # (e.g. event_type Literal narrowing, extra-field rejection). Without this,
    # EVERY real hook POST over HTTP would 400 on observed_at. (A4 hook-body
    # fix — gate-2 catch; cross-checked end-to-end by Track D.)
    try:
        client_event = _HookEventPayload.model_validate_json(raw_body)
    except Exception as exc:
        return JSONResponse(
            {"error": "invalid_payload", "detail": str(exc)},
            status_code=400,
        )

    event = HookEvent(
        event_type=client_event.event_type,
        agent_id=request.state.argus_agent_id,
        pane_tty=client_event.pane_tty,
        observed_at=client_event.observed_at,
        payload=client_event.payload,
    )

    queue = get_hook_event_queue()
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        try:
            queue.get_nowait()  # drop oldest
        except asyncio.QueueEmpty:
            pass
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            _log.warning(
                "hook event queue full after drop-oldest; event dropped",
                extra={"agent_id": event.agent_id, "event_type": event.event_type},
            )

    return Response(status_code=204)


def register_hook_endpoint(app: Starlette) -> None:
    """Mount POST /hooks/event onto the existing Starlette app (created by
    artemis.daemon.mcp_server.create_mcp_server). Caller invokes this after
    create_mcp_server returns, before passing to uvicorn.

    NOTE: the wiring call site in argus/daemon/server.py is NOT modified by
    this worker — it's a path-a follow-up by tl-sessions + pm-argus after
    completion review. This function exists ready for that wiring."""
    app.routes.append(
        Route("/hooks/event", endpoint=_hook_event_handler, methods=["POST"]),
    )
