"""Reference stub plugin for Argus Phase A.a2 verification.

NOT a production plugin — only used by Surface D's subprocess verification
harness to satisfy CR-A items 9 + 10 FULL. Phase F plugins implement the
same handshake via the (future) plugin-developer SDK.

Runnable as: python -m artemis._reference_stub

Environment variables:
  ARTEMIS_CONTROL_SOCK   (required) path to the daemon's per-plugin UDS
  STUB_PLUGIN_NAME     plugin name sent in REGISTER; if unset, derived from
                       the socket path (second-to-last path component of
                       ARTEMIS_CONTROL_SOCK, e.g. /run/artemis/plugins/<name>/...)
  STUB_CRASH_AFTER_REGISTER  if set to "1", exits immediately after REGISTER
                             (used by verification harness crash-loop tests)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import pathlib
import signal
import sys
import time
import uuid

import zmq
import zmq.asyncio
from pydantic import TypeAdapter

from artemis._interfaces import ARTEMIS_CONTROL_SOCK_ENV
from artemis.plugin.control_plane_messages import (
    DaemonToPluginMessage,
    DrainMessage,
    DrainResponse,
    HealthCheckMessage,
    HealthCheckResponse,
    RegisterMessage,
    ShutdownMessage,
    ShutdownResponse,
)

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s [reference-stub] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger(__name__)

_daemon_adapter: TypeAdapter[DaemonToPluginMessage] = TypeAdapter(DaemonToPluginMessage)


async def _run() -> None:
    sock_path = os.environ.get(ARTEMIS_CONTROL_SOCK_ENV)
    if not sock_path:
        log.error("ARTEMIS_CONTROL_SOCK not set; cannot connect to daemon")
        sys.exit(1)

    # Derive plugin_name: prefer explicit STUB_PLUGIN_NAME; fall back to the
    # parent directory of the socket path (e.g. /run/artemis/plugins/<name>/...)
    plugin_name = os.environ.get("STUB_PLUGIN_NAME")
    if not plugin_name and sock_path:
        plugin_name = pathlib.Path(sock_path).parent.name
    if not plugin_name:
        plugin_name = "reference-stub"
    crash_after_register = os.environ.get("STUB_CRASH_AFTER_REGISTER") == "1"

    ctx = zmq.asyncio.Context()
    socket: zmq.asyncio.Socket = ctx.socket(zmq.DEALER)
    socket.connect(f"ipc://{sock_path}")
    log.debug("connected to %s", sock_path)

    # Signal: SIGTERM → request clean shutdown (exit 143 = 128+15)
    _term = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, _term.set)

    def _send(msg: object) -> asyncio.coroutines.Coroutine[object, object, None]:  # type: ignore[type-arg]
        data = json.dumps(msg.model_dump(mode="json")).encode()  # type: ignore[attr-defined]
        return socket.send_multipart([data])

    # 3. Send REGISTER
    reg = RegisterMessage(
        type="REGISTER",
        correlation_id=str(uuid.uuid4()),
        plugin_name=plugin_name,
        pid=os.getpid(),
        started_at=time.time(),
    )
    await _send(reg)
    log.debug("sent REGISTER plugin_name=%r pid=%d", plugin_name, os.getpid())

    if crash_after_register:
        # Crash mode: used by verification harness to trigger FAILED_BACKOFF
        log.debug("STUB_CRASH_AFTER_REGISTER=1; exiting immediately")
        socket.close(linger=0)
        ctx.term()
        sys.exit(1)

    # 4. Main receive loop
    while not _term.is_set():
        try:
            frames = await asyncio.wait_for(socket.recv_multipart(), timeout=0.5)
        except asyncio.TimeoutError:
            continue
        except asyncio.CancelledError:
            break

        if not frames:
            continue

        try:
            data = json.loads(frames[-1])
            msg = _daemon_adapter.validate_python(data)
        except Exception as exc:
            log.warning("malformed message: %s; ignoring", exc)
            continue

        if isinstance(msg, HealthCheckMessage):
            log.debug("HEALTH_CHECK received (correlation_id=%s)", msg.correlation_id)
            await _send(
                HealthCheckResponse(
                    type="HEALTH_CHECK_RESPONSE",
                    correlation_id=msg.correlation_id,
                )
            )

        elif isinstance(msg, DrainMessage):
            log.debug(
                "DRAIN received (grace=%.1fs reason=%r)", msg.grace_seconds, msg.reason
            )
            await _send(
                DrainResponse(
                    type="DRAIN_RESPONSE",
                    correlation_id=msg.correlation_id,
                )
            )
            # Honour the drain signal: exit after a brief yield
            await asyncio.sleep(0.1)
            break

        elif isinstance(msg, ShutdownMessage):
            log.debug("SHUTDOWN received (reason=%r)", msg.reason)
            await _send(
                ShutdownResponse(
                    type="SHUTDOWN_RESPONSE",
                    correlation_id=msg.correlation_id,
                )
            )
            break

        else:
            log.debug("unhandled message type %r; ignoring", getattr(msg, "type", "?"))

    socket.close(linger=0)
    ctx.term()

    if _term.is_set():
        log.debug("exiting on SIGTERM (143)")
        sys.exit(143)

    log.debug("exiting cleanly (0)")
    sys.exit(0)


if __name__ == "__main__":
    asyncio.run(_run())
