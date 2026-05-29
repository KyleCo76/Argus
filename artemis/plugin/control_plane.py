"""Control-plane ZMQ ROUTER server for Argus plugin sub-processes.

One ControlPlaneServer instance per plugin, bound to a per-plugin Unix Domain
Socket at ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE. Receives JSON-framed
PluginToDaemonMessage from the plugin's DEALER socket and dispatches to
LifecycleHandler (real logic) or stubs (not_implemented_v1).

Daemon-initiated requests (HEALTH_CHECK / DRAIN / SHUTDOWN) use
correlation_id + asyncio.Future for pending-reply tracking.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from typing import Any, Protocol

import zmq
import zmq.asyncio
from pydantic import TypeAdapter

from artemis._interfaces import ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE, EventBus, MiddlewareChain
from artemis.plugin.control_plane_messages import (
    ClaimSessionMessage,
    ClaimSessionResponse,
    DaemonToPluginMessage,
    DrainMessage,
    DrainResponse,
    EventBroadcastMessage,
    HealthCheckMessage,
    HealthCheckResponse,
    MiddlewareInvokeMessage,
    MiddlewareInvokeResponse,
    MiddlewareRegisterMessage,
    MiddlewareRegisterResponse,
    MiddlewareReplyMessage,
    PluginToDaemonMessage,
    RegisterMessage,
    RegisterResponse,
    ReleaseSessionMessage,
    ReleaseSessionResponse,
    ShutdownMessage,
    ShutdownResponse,
    SpawnTmuxSessionMessage,
    SpawnTmuxSessionResponse,
    SubscribeEventMessage,
    SubscribeEventResponse,
)

log = logging.getLogger(__name__)

# Module-level adapter — built once; validates inbound JSON dicts to typed union.
_inbound_adapter: TypeAdapter[PluginToDaemonMessage] = TypeAdapter(PluginToDaemonMessage)


# ---------------------------------------------------------------------------
# LifecycleHandler Protocol — Surface C's state_machine implements this
# ---------------------------------------------------------------------------


class LifecycleHandler(Protocol):
    async def on_register(self, plugin_name: str, pid: int, started_at: float) -> None:
        """Called when REGISTER arrives. Surface C transitions spawning→healthy here."""
        ...


# ---------------------------------------------------------------------------
# ControlPlaneServer
# ---------------------------------------------------------------------------


class ControlPlaneServer:
    def __init__(
        self,
        plugin_name: str,
        lifecycle_handler: LifecycleHandler,
        *,
        sock_path_template: str = ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE,
        event_bus: EventBus | None = None,
        middleware_chain: MiddlewareChain | None = None,
    ) -> None:
        self._plugin_name = plugin_name
        self._lifecycle_handler = lifecycle_handler
        self._sock_path = sock_path_template.format(plugin_name=plugin_name)
        self._socket: zmq.asyncio.Socket | None = None
        self._dispatch_task: asyncio.Task[None] | None = None
        # Pending daemon-initiated request/reply futures, keyed by correlation_id.
        self._pending: dict[str, asyncio.Future[Any]] = {}
        # Identity of the connected plugin DEALER; set on first inbound frame.
        self._client_identity: bytes | None = None
        # Phase F path-a wiring (None until supervisor passes; both optional
        # to preserve backward-compat with existing test fixtures + paths).
        self._event_bus = event_bus
        self._middleware_chain = middleware_chain

    async def start(self) -> None:
        """Bind UDS, start the dispatch loop as a background asyncio task."""
        os.makedirs(os.path.dirname(self._sock_path), exist_ok=True)
        ctx = zmq.asyncio.Context.instance()
        self._socket = ctx.socket(zmq.ROUTER)
        self._socket.bind(f"ipc://{self._sock_path}")
        self._dispatch_task = asyncio.create_task(self._dispatch_loop())

    async def stop(self) -> None:
        """Cancel the dispatch loop, close the socket, unlink the UDS path."""
        if self._dispatch_task is not None:
            self._dispatch_task.cancel()
            try:
                await self._dispatch_task
            except asyncio.CancelledError:
                pass
            self._dispatch_task = None
        if self._socket is not None:
            self._socket.close(linger=0)
            self._socket = None
        try:
            os.unlink(self._sock_path)
        except FileNotFoundError:
            pass

    async def send_health_check(self, *, timeout_seconds: float = 5.0) -> HealthCheckResponse:
        """Send HEALTH_CHECK to the plugin; await response within timeout.

        Raises asyncio.TimeoutError on no reply.
        """
        correlation_id = str(uuid.uuid4())
        msg = HealthCheckMessage(
            type="HEALTH_CHECK",
            correlation_id=correlation_id,
            ts=time.time(),
        )
        result = await self._send_request(msg, correlation_id, timeout_seconds=timeout_seconds)
        assert isinstance(result, HealthCheckResponse)
        return result

    async def send_drain(
        self, *, grace_seconds: float, reason: str | None = None
    ) -> DrainResponse:
        """Send DRAIN; await response within grace_seconds + 1s safety margin."""
        correlation_id = str(uuid.uuid4())
        msg = DrainMessage(
            type="DRAIN",
            correlation_id=correlation_id,
            reason=reason,
            grace_seconds=grace_seconds,
        )
        result = await self._send_request(
            msg, correlation_id, timeout_seconds=grace_seconds + 1.0
        )
        assert isinstance(result, DrainResponse)
        return result

    async def send_shutdown(self, *, reason: str | None = None) -> ShutdownResponse:
        """Send SHUTDOWN; await response within 5s."""
        correlation_id = str(uuid.uuid4())
        msg = ShutdownMessage(
            type="SHUTDOWN",
            correlation_id=correlation_id,
            reason=reason,
        )
        result = await self._send_request(msg, correlation_id, timeout_seconds=5.0)
        assert isinstance(result, ShutdownResponse)
        return result

    async def broadcast_event(
        self, event_topic: str, event_data: dict[str, Any]
    ) -> None:
        """Send EVENT_BROADCAST fire-and-forget; no response awaited."""
        if self._client_identity is None:
            log.warning(
                "control_plane: broadcast_event called before plugin %r connected; skipping",
                self._plugin_name,
            )
            return
        msg = EventBroadcastMessage(
            type="EVENT_BROADCAST",
            correlation_id=str(uuid.uuid4()),
            event_topic=event_topic,
            event_data=event_data,
            ts=time.time(),
        )
        await self._send_to(self._client_identity, msg)

    async def send_middleware_invoke(
        self,
        middleware_id: str,
        request_ctx: dict[str, Any],
        *,
        timeout_seconds: float = 2.0,
    ) -> dict[str, Any]:
        """Send MIDDLEWARE_INVOKE to the plugin; await MIDDLEWARE_REPLY within
        timeout. Returns dict with keys {result: dict | None, error: str | None}
        matching MiddlewareReplyMessage shape.

        Phase F MiddlewareChainImpl's per-plugin invoke callback (registered via
        middleware_chain.register_plugin_callback during plugin healthy transition)
        closes over this method to dispatch chain positions.

        On asyncio.TimeoutError: re-raises so MiddlewareChainImpl.invoke_chain
        catches + WARN-skips the position per sealed invariant.
        """
        correlation_id = str(uuid.uuid4())
        msg = MiddlewareInvokeMessage(
            type="MIDDLEWARE_INVOKE",
            correlation_id=correlation_id,
            middleware_id=middleware_id,
            request_ctx=request_ctx,
        )
        result = await self._send_request(msg, correlation_id, timeout_seconds=timeout_seconds)
        if isinstance(result, MiddlewareReplyMessage):
            return {"result": result.result, "error": result.error}
        raise RuntimeError(
            f"control_plane: send_middleware_invoke got non-MiddlewareReplyMessage:"
            f" {type(result).__name__}"
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _send_request(
        self,
        msg: DaemonToPluginMessage,
        correlation_id: str,
        *,
        timeout_seconds: float,
    ) -> Any:
        if self._client_identity is None:
            raise RuntimeError(
                f"control_plane: no plugin connected for {self._plugin_name!r}"
            )
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()
        self._pending[correlation_id] = fut
        await self._send_to(self._client_identity, msg)
        try:
            return await asyncio.wait_for(fut, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            self._pending.pop(correlation_id, None)
            raise

    async def _send_to(self, identity: bytes, msg: DaemonToPluginMessage) -> None:
        assert self._socket is not None
        data = json.dumps(msg.model_dump(mode="json")).encode()
        await self._socket.send_multipart([identity, data])

    async def _dispatch_loop(self) -> None:
        """Receive messages indefinitely; parse + dispatch by type."""
        socket = self._socket
        assert socket is not None
        while True:
            try:
                frames = await socket.recv_multipart()
            except asyncio.CancelledError:
                break
            except zmq.ZMQError:
                break
            if len(frames) < 2:
                log.warning(
                    "control_plane: unexpected frame count %d from unknown sender; ignoring",
                    len(frames),
                )
                continue
            identity = frames[0]
            # Store identity on first contact so daemon-initiated sends know the target.
            if self._client_identity is None:
                self._client_identity = identity
            try:
                data = json.loads(frames[-1])
                msg = _inbound_adapter.validate_python(data)
            except Exception as exc:
                log.warning(
                    "control_plane: malformed message from %r: %s; ignoring", identity, exc
                )
                continue
            try:
                await self._handle(msg, identity)
            except Exception as exc:
                log.error(
                    "control_plane: unhandled error dispatching %r from %r: %s",
                    data.get("type") if isinstance(data, dict) else "?",
                    identity,
                    exc,
                )

    async def _handle(self, msg: PluginToDaemonMessage, identity: bytes) -> None:
        """Per-type dispatch — real handlers for lifecycle; not_implemented stubs for the rest."""

        # Resolve pending daemon-initiated request futures first.
        if isinstance(
            msg,
            (HealthCheckResponse, DrainResponse, ShutdownResponse, MiddlewareInvokeResponse,
             MiddlewareReplyMessage),
        ):
            fut = self._pending.pop(msg.correlation_id, None)
            if fut is not None and not fut.done():
                fut.set_result(msg)
            return

        if isinstance(msg, RegisterMessage):
            await self._lifecycle_handler.on_register(
                msg.plugin_name, msg.pid, msg.started_at
            )
            await self._send_to(
                identity,
                RegisterResponse(
                    type="REGISTER_RESPONSE",
                    correlation_id=msg.correlation_id,
                    registered_at=time.time(),
                ),
            )

        elif isinstance(msg, SubscribeEventMessage):
            if self._event_bus is not None:
                # Phase 2: use subscribe_full if the event_bus supports it
                # (EventRouter), else fall back to plain subscribe (EventBusImpl).
                if hasattr(self._event_bus, "subscribe_full"):
                    from artemis.plugin.event_router import EventMode
                    self._event_bus.subscribe_full(  # type: ignore[union-attr]
                        self._plugin_name,
                        msg.event_topic,
                        EventMode(msg.mode),
                        msg.weight,
                        msg.sort_name,
                    )
                else:
                    self._event_bus.subscribe(self._plugin_name, msg.event_topic)
            else:
                log.info(
                    "control_plane: SUBSCRIBE_EVENT received but no event_bus wired;"
                    " plugin healthy-transition wiring not complete",
                )
            await self._send_to(
                identity,
                SubscribeEventResponse(
                    type="SUBSCRIBE_EVENT_RESPONSE",
                    correlation_id=msg.correlation_id,
                ),
            )

        elif isinstance(msg, MiddlewareRegisterMessage):
            if self._middleware_chain is not None:
                self._middleware_chain.register_middleware(
                    plugin_id=self._plugin_name,
                    middleware_id=msg.middleware_id,
                    priority=msg.priority,
                    capability_filters=msg.capability_filters,
                )
            else:
                log.info(
                    "control_plane: MIDDLEWARE_REGISTER received but no middleware_chain"
                    " wired; stubbed response (Phase F path-a wiring not active)",
                )
            await self._send_to(
                identity,
                MiddlewareRegisterResponse(
                    type="MIDDLEWARE_REGISTER_RESPONSE",
                    correlation_id=msg.correlation_id,
                ),
            )

        elif isinstance(msg, MiddlewareReplyMessage):
            log.info(
                "control_plane: stubbed message type %s received; not implemented in v1",
                msg.type,
            )

        elif isinstance(msg, ClaimSessionMessage):
            log.info(
                "control_plane: stubbed message type CLAIM_SESSION received; not implemented in v1"
            )
            await self._send_to(
                identity,
                ClaimSessionResponse(
                    type="CLAIM_SESSION_RESPONSE",
                    correlation_id=msg.correlation_id,
                ),
            )

        elif isinstance(msg, SpawnTmuxSessionMessage):
            log.info(
                "control_plane: stubbed message type %s received; not implemented in v1",
                msg.type,
            )
            await self._send_to(
                identity,
                SpawnTmuxSessionResponse(
                    type="SPAWN_TMUX_SESSION_RESPONSE",
                    correlation_id=msg.correlation_id,
                ),
            )

        elif isinstance(msg, ReleaseSessionMessage):
            log.info(
                "control_plane: stubbed message type %s received; not implemented in v1",
                msg.type,
            )
            await self._send_to(
                identity,
                ReleaseSessionResponse(
                    type="RELEASE_SESSION_RESPONSE",
                    correlation_id=msg.correlation_id,
                ),
            )
