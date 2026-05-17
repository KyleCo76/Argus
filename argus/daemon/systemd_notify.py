"""sd_notify helper for systemd Type=notify service integration.

Argus daemon is a systemd Type=notify service; on startup, after the HTTP
server is accepting connections AND the SQLite database is open, the daemon
must signal readiness via sd_notify("READY=1"). systemd then transitions
the service state to 'active' and (if applicable) starts any units that
depend on argus.service.

Protocol (sd_notify(3)):
  - Read NOTIFY_SOCKET env-var (set by systemd to the notification socket path)
  - Write 'READY=1\\n' (or other status states like 'STOPPING=1', 'STATUS=...')
    to the UDS at that path via SOCK_DGRAM
  - Stateless; no response expected

Behavior outside systemd:
  - NOTIFY_SOCKET unset → no-op (log debug + return); allows daemon to run
    in dev environments without systemd
"""

import logging
import os
import socket

_log = logging.getLogger(__name__)


def sd_notify(state: str) -> None:
    """Send a state notification to systemd via NOTIFY_SOCKET.

    state: the notification payload (e.g., 'READY=1', 'STOPPING=1', 'STATUS=...').

    No-op if NOTIFY_SOCKET env-var is unset.
    Raises OSError if NOTIFY_SOCKET is set but the socket write fails.
    """
    notify_socket = os.environ.get("NOTIFY_SOCKET")
    if notify_socket is None:
        _log.debug("sd_notify: NOTIFY_SOCKET not set; no-op (not running under systemd)")
        return

    # sd_notify(3): socket path may start with '@' to indicate the abstract
    # socket namespace. The kernel expects a null-byte prefix in that case.
    socket_path: str | bytes = notify_socket
    if notify_socket.startswith("@"):
        socket_path = b"\0" + notify_socket[1:].encode()

    payload = state if state.endswith("\n") else state + "\n"

    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.sendto(payload.encode(), socket_path)

    _log.debug("sd_notify: sent %r to %s", state, notify_socket)
