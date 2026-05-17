"""Sealed interface contracts between Argus Phase A sub-areas a1 and a2.

This module is the converged contract from the a1↔a2 interface sketch
convergence (2026-05-17). It is the AUTHORITATIVE source for worker
dispatches that touch cross-sub-area surfaces — workers reference Protocol
classes and constants here, not the draft sketch memos.

Source memos (for context, not for worker reference):
- docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md
  (tl-daemon-core's first-pass)
- docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a2-response.md
  (tl-plugin-foundation's response)
- docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a1-counter-response.md
  (tl-daemon-core's convergence-complete counter-response)

Sealed: 2026-05-17. Changes require both TLs (tl-daemon-core +
tl-plugin-foundation) to coordinate via PM-Argus before re-staging.

Sections:
  - a1-owned: ProcessSupervisor + ProcessHandle + ExitInfo + Database Protocols
    (encoded by tl-daemon-core; deferred until W1+W2 land — Protocols derived
    from the concrete classes the workers produce, not from brief specs alone)
  - a2-owned: control-plane socket env contract + plugin-spawn env shape +
    spawning-timeout bounds
"""

from typing import Final, TypedDict

# ============================================================================
# a1-owned section: process supervisor + database
# ============================================================================
# Encoded by tl-daemon-core after W1 (storage + token) and W2 (process
# supervisor) workers land. Until then, this section is a placeholder; a2's
# Surface A (manifest schema) worker does NOT depend on these Protocols.
#
# Expected Protocols (per the sealed sketch + counter-response):
#   class ProcessSupervisor(Protocol):
#       async def spawn(self, name: str, argv: list[str], *,
#                       env: dict[str, str] | None = None,
#                       cwd: str | os.PathLike | None = None,
#                       on_exit: Callable[[ExitInfo], Awaitable[None]] | None = None,
#                       ) -> ProcessHandle: ...
#       async def kill(self, handle: ProcessHandle, *,
#                      signal: int = signal.SIGTERM,
#                      grace_seconds: float = 5.0) -> None: ...
#
#   @dataclass(frozen=True)
#   class ProcessHandle:
#       pid: int
#       name: str
#       started_at: float
#       def is_alive(self) -> bool: ...
#
#   @dataclass(frozen=True)
#   class ExitInfo:
#       handle: ProcessHandle
#       exit_code: int | None
#       signal: int | None
#       runtime_seconds: float
#       last_stderr: bytes
#
#   class Database(Protocol):
#       async def execute(self, sql: str, params: Sequence = ()) -> None: ...
#       async def fetch_one(self, sql: str, params: Sequence = ()) -> Row | None: ...
#       async def fetch_all(self, sql: str, params: Sequence = ()) -> list[Row]: ...
#       def transaction(self) -> AsyncContextManager[None]: ...
#
#   async def get_db() -> Database: ...
#
# Sealed implementation details (apply to the concrete classes):
#   - SQLite WAL mode + busy_timeout=5000
#   - aiosqlite as the async backend
#   - Discovery-based migrations from argus/db/migrations/ (core) and
#     argus/plugin/migrations/ (a2 plugin tables), lexicographic order within
#     package, `-- depends_on: [...]` header resolves cross-package ordering
#   - Shared audit_log (NOT split) with `source IN ('core', 'plugin')`
#     discriminator; columns:
#         (id, ts, source, agent_id, plugin_id NULLABLE, event_type, details JSON)
#   - Supervisor in a dedicated OS thread; asyncio.run_coroutine_threadsafe
#     bridge for on_exit delivery; pdeathsig=SIGKILL at fork


# ============================================================================
# a2-owned section: control-plane env contract + plugin spawn shape
# ============================================================================

ARGUS_CONTROL_SOCK_ENV: Final[str] = "ARGUS_CONTROL_SOCK"
"""Environment variable carrying the per-plugin control-plane UDS path.

The a2 supervisor creates + binds the UDS pre-spawn at
ARGUS_CONTROL_SOCK_PATH_TEMPLATE.format(plugin_name=<name>), then passes this
env-var to the plugin process via a1.supervisor.spawn(env={...}). The plugin
reads this env-var on startup, connects back to the socket, and sends its
first REGISTER message — at which point a2's state machine fires
spawning → healthy.
"""

ARGUS_CONTROL_SOCK_PATH_TEMPLATE: Final[str] = (
    "/run/argus/plugins/{plugin_name}/control.sock"
)
"""Per-plugin control-plane Unix Domain Socket path template.

{plugin_name} substitutes the plugin's manifest [plugin].name field. The
parent directory /run/argus/plugins/<plugin_name>/ must exist and be writable
by the daemon user before bind. The a2 supervisor owns the entire socket
lifecycle (create / bind / listen / accept / close); a1's supervisor is
socket-agnostic.
"""


class PluginSpawnEnv(TypedDict, total=False):
    """Environment-variable shape the a2 supervisor sets when spawning a plugin.

    Sealed entries (always set by the a2 supervisor):
      - ARGUS_CONTROL_SOCK: path to the per-plugin control-plane UDS
        (formatted from ARGUS_CONTROL_SOCK_PATH_TEMPLATE)
      - PYTHONUNBUFFERED: '1' — stdio multiplexing safety per plan §Phase-A
        <mandatory>; prevents buffering deadlocks when supervisor drains stderr
        on line-delimited JSON framed plugin output

    Plugin-provided entries (from the manifest [plugin.env] section, if any)
    are merged on top of the sealed entries; sealed entries take precedence
    on key collision.
    """

    ARGUS_CONTROL_SOCK: str
    PYTHONUNBUFFERED: str


# ----------------------------------------------------------------------------
# Spawning-timeout bounds (manifest field `lifecycle.spawning_timeout_seconds`)
# ----------------------------------------------------------------------------
# After a2 calls a1.supervisor.spawn() and the plugin process starts, a2's
# state machine begins a spawning_timeout countdown. If the plugin does not
# send REGISTER on the control-plane UDS within that window, the state machine
# fires spawning → failed_backoff and calls a1.supervisor.kill(handle).
#
# Manifest authors may override the default via [lifecycle].spawning_timeout_seconds
# within the sealed MIN/MAX bounds below. The manifest schema (argus/plugin/
# manifest.py) imports these constants for its Pydantic validator.

SPAWNING_TIMEOUT_DEFAULT_SECONDS: Final[int] = 10
"""Default spawning timeout if manifest does not override."""

SPAWNING_TIMEOUT_MIN_SECONDS: Final[int] = 5
"""Minimum allowed spawning timeout (manifest values below this are rejected)."""

SPAWNING_TIMEOUT_MAX_SECONDS: Final[int] = 60
"""Maximum allowed spawning timeout (manifest values above this are rejected)."""


# ----------------------------------------------------------------------------
# Plugin handshake protocol summary (informational; referenced by manifest
# schema docs + state machine implementation)
# ----------------------------------------------------------------------------
# 1. a2 supervisor creates + binds UDS at
#    ARGUS_CONTROL_SOCK_PATH_TEMPLATE.format(plugin_name=<name>)
# 2. a2 supervisor calls a1.supervisor.spawn(name, argv, env={...PluginSpawnEnv...})
#    where argv is derived from manifest [plugin].entrypoint (a2-internal detail;
#    not part of this cross-sub-area contract — a1 sees it as opaque list[str])
# 3. Plugin process reads ARGUS_CONTROL_SOCK env, connects back to the UDS
# 4. Plugin sends REGISTER on the socket; a2 state machine transitions
#    spawning → healthy
# 5. If no REGISTER within manifest.lifecycle.spawning_timeout_seconds (default
#    SPAWNING_TIMEOUT_DEFAULT_SECONDS, range
#    [SPAWNING_TIMEOUT_MIN_SECONDS, SPAWNING_TIMEOUT_MAX_SECONDS]):
#    a2 state machine fires spawning → failed_backoff and calls
#    a1.supervisor.kill(handle); restart-with-backoff (1s → 2s → 4s cap 5min,
#    max 5/min → disabled) is owned by the state machine, not the supervisor.
