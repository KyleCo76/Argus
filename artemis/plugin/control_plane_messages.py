"""Control-plane RPC message schema for the Argus plugin sub-process protocol.

12 sealed message types (4 lifecycle + 2 events + 3 middleware + 3 session ops)
+ 10 response types + 2 Discriminator unions (PluginToDaemonMessage /
DaemonToPluginMessage).

Wire format: JSON-framed over ZMQ DEALER↔ROUTER Unix Domain Sockets.
Phase F extends per-variant fields; schema sealed at Phase A.a2.
"""

from __future__ import annotations

import time
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Discriminator, Field

# ---------------------------------------------------------------------------
# Shared base — config + correlation_id inherited by all variants
# ---------------------------------------------------------------------------


class _Base(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    correlation_id: str


# ---------------------------------------------------------------------------
# Lifecycle messages (4) — real handlers in ControlPlaneServer
# ---------------------------------------------------------------------------


class RegisterMessage(_Base):
    type: Literal["REGISTER"]
    plugin_name: str
    pid: int
    started_at: float


class HealthCheckMessage(_Base):
    type: Literal["HEALTH_CHECK"]
    ts: float


class DrainMessage(_Base):
    type: Literal["DRAIN"]
    reason: str | None = None
    grace_seconds: float


class ShutdownMessage(_Base):
    type: Literal["SHUTDOWN"]
    reason: str | None = None


# ---------------------------------------------------------------------------
# Event messages (2) — stub handlers; Phase F implements
# ---------------------------------------------------------------------------


class SubscribeEventMessage(_Base):
    type: Literal["SUBSCRIBE_EVENT"]
    event_topic: str
    # Phase 2 extension: subscription metadata (optional; defaults preserve
    # backward compatibility with existing wire clients)
    mode: Literal["listener", "transformer"] = "listener"
    weight: int = 0
    sort_name: str = ""


class EventBroadcastMessage(_Base):
    type: Literal["EVENT_BROADCAST"]
    event_topic: str
    event_data: dict[str, Any] = Field(default_factory=dict)
    ts: float


# ---------------------------------------------------------------------------
# Middleware messages (3) — stub handlers; Phase F implements
# ---------------------------------------------------------------------------


class MiddlewareRegisterMessage(_Base):
    type: Literal["MIDDLEWARE_REGISTER"]
    middleware_id: str
    priority: int
    capability_filters: list[str] = Field(default_factory=list)


class MiddlewareInvokeMessage(_Base):
    type: Literal["MIDDLEWARE_INVOKE"]
    middleware_id: str
    request_ctx: dict[str, Any] = Field(default_factory=dict)


class MiddlewareReplyMessage(_Base):
    type: Literal["MIDDLEWARE_REPLY"]
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


# ---------------------------------------------------------------------------
# Session op messages (3) — stub handlers; session manager TBD
# ---------------------------------------------------------------------------


class ClaimSessionMessage(_Base):
    type: Literal["CLAIM_SESSION"]
    session_id: str
    reason: str | None = None


class SpawnTmuxSessionMessage(_Base):
    type: Literal["SPAWN_TMUX_SESSION"]
    session_template: str
    parent_id: str | None = None


class ReleaseSessionMessage(_Base):
    type: Literal["RELEASE_SESSION"]
    session_id: str
    reason: str | None = None


# ---------------------------------------------------------------------------
# Response messages — all echo correlation_id; real payload only for lifecycle
# ---------------------------------------------------------------------------


class RegisterResponse(_Base):
    type: Literal["REGISTER_RESPONSE"]
    registered_at: float = Field(default_factory=time.time)


class HealthCheckResponse(_Base):
    type: Literal["HEALTH_CHECK_RESPONSE"]


class DrainResponse(_Base):
    type: Literal["DRAIN_RESPONSE"]


class ShutdownResponse(_Base):
    type: Literal["SHUTDOWN_RESPONSE"]


class SubscribeEventResponse(_Base):
    type: Literal["SUBSCRIBE_EVENT_RESPONSE"]
    error: str | None = None


class MiddlewareRegisterResponse(_Base):
    type: Literal["MIDDLEWARE_REGISTER_RESPONSE"]
    error: str = "not_implemented_v1"


class MiddlewareInvokeResponse(_Base):
    type: Literal["MIDDLEWARE_INVOKE_RESPONSE"]
    error: str = "not_implemented_v1"


class ClaimSessionResponse(_Base):
    type: Literal["CLAIM_SESSION_RESPONSE"]
    error: str = "not_implemented_v1"


class SpawnTmuxSessionResponse(_Base):
    type: Literal["SPAWN_TMUX_SESSION_RESPONSE"]
    error: str = "not_implemented_v1"


class ReleaseSessionResponse(_Base):
    type: Literal["RELEASE_SESSION_RESPONSE"]
    error: str = "not_implemented_v1"


# ---------------------------------------------------------------------------
# Discriminator unions — consumed by ControlPlaneServer for parse + dispatch
# ---------------------------------------------------------------------------

# Inbound (daemon receives from plugins):
PluginToDaemonMessage = Annotated[
    Union[
        RegisterMessage,
        SubscribeEventMessage,
        MiddlewareRegisterMessage,
        MiddlewareReplyMessage,
        ClaimSessionMessage,
        SpawnTmuxSessionMessage,
        ReleaseSessionMessage,
        # Responses to daemon-initiated requests:
        HealthCheckResponse,
        DrainResponse,
        ShutdownResponse,
        MiddlewareInvokeResponse,
    ],
    Discriminator("type"),
]

# Outbound (daemon sends to plugins):
DaemonToPluginMessage = Annotated[
    Union[
        HealthCheckMessage,
        DrainMessage,
        ShutdownMessage,
        EventBroadcastMessage,
        MiddlewareInvokeMessage,
        # Responses to plugin-initiated requests:
        RegisterResponse,
        SubscribeEventResponse,
        MiddlewareRegisterResponse,
        ClaimSessionResponse,
        SpawnTmuxSessionResponse,
        ReleaseSessionResponse,
    ],
    Discriminator("type"),
]
