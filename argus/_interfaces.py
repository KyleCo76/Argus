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
    (encoded by tl-daemon-core 2026-05-17 per a2's prioritize-on-flag request;
    ProcessSupervisor/Handle/ExitInfo transcribed from W2's concrete
    argus/daemon/supervisor.py [sealed]; Database Protocol transcribed from W1
    brief specs + interface sketch §Surface 2 since W1's concrete
    argus/db/__init__.py not yet landed at encode time — W1 may surface minor
    signature refinements when it lands; tl-daemon-core will follow up)
  - a2-owned: control-plane socket env contract + plugin-spawn env shape +
    spawning-timeout bounds
"""

import os
from collections.abc import Callable, Coroutine, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, Final, Protocol, TypedDict

import aiosqlite

# ============================================================================
# a1-owned section: process supervisor + database
# ============================================================================
# Encoded by tl-daemon-core 2026-05-17 (post-W2 completion; pre-W1 completion).
# ProcessSupervisor/Handle/ExitInfo Protocols are transcribed from W2's actual
# argus/daemon/supervisor.py (sealed implementation). Database Protocol is
# transcribed from W1 brief specs + interface sketch §Surface 2; W1's concrete
# argus/db/__init__.py may surface minor signature refinements when it lands.
#
# Sealed implementation details (apply to concrete classes; do not change
# without both-TL + PM-Argus coordination):
#   - SQLite WAL mode + busy_timeout=5000
#   - aiosqlite as the async backend
#   - Discovery-based migrations from argus/db/migrations/ (core) and
#     argus/plugin/migrations/ (a2 plugin tables); lexicographic within package;
#     `-- depends_on: [...]` header resolves cross-package ordering
#   - Shared audit_log (NOT split) with `source IN ('core', 'plugin')` discriminator;
#     columns: (id, ts, source, agent_id, plugin_id NULLABLE, event_type, details JSON)
#   - Supervisor in dedicated OS thread; asyncio.run_coroutine_threadsafe bridge
#     for on_exit delivery; pdeathsig=SIGKILL via ctypes prctl at fork


# ----------------------------------------------------------------------------
# Process supervisor surface (a1 owns; a2 consumes for plugin spawn)
# ----------------------------------------------------------------------------


@dataclass(frozen=True)
class ProcessHandle:
    """Identifier + metadata for a supervised sub-process.

    Returned by ProcessSupervisor.spawn(). Frozen — supervisor mutates internal
    state (e.g., reaping); consumers treat the handle as immutable.
    """

    pid: int
    """OS process ID."""

    name: str
    """Caller-supplied identifier (e.g., plugin manifest name); surfaces in
    audit log + diagnostic logs."""

    started_at: float
    """Monotonic timestamp (from time.monotonic()) at spawn moment; for uptime
    + crash-loop window computation by a2's state machine."""

    def is_alive(self) -> bool:
        """Cheap process-table check (typically os.kill(pid, 0) and catch
        OSError). Not authoritative for terminal-state; consumers should
        await the ExitInfo via on_exit for confirmation."""
        ...


@dataclass(frozen=True)
class ExitInfo:
    """Terminal-state record delivered to on_exit callback after waitpid reap.

    Frozen; fires exactly once per spawned process even on crash.
    """

    handle: ProcessHandle
    """The ProcessHandle this exit corresponds to."""

    exit_code: int | None
    """Process exit code (0-255). None if killed by signal."""

    signal: int | None
    """Signal number that terminated the process. None if exited normally."""

    runtime_seconds: float
    """Wall-clock seconds from spawn to reap; for crash-loop window
    computation by a2's restart-backoff state machine."""

    last_stderr: bytes
    """Best-effort last ~4 KB of process stderr (drained from supervisor's
    pipe after waitpid reap). For autopsy / debugging; NOT a log replacement.
    May be empty (b'') if the process wrote nothing to stderr."""


class ProcessSupervisor(Protocol):
    """Cross-thread process supervisor for plugin sub-processes.

    Concrete: argus/daemon/supervisor.py (W2 deliverable; 397 LOC). Owns a
    dedicated OS thread for SIGCHLD / waitpid reaping; bridges back to asyncio
    via asyncio.run_coroutine_threadsafe for on_exit delivery.

    Sealed invariants on every concrete implementation:
      - Dedicated OS thread for waitpid (NOT asyncio task — kernel signal
        isolation from event loop)
      - asyncio.run_coroutine_threadsafe for on_exit delivery (cross-thread)
      - pdeathsig=SIGKILL on every spawn (PR_SET_PDEATHSIG via ctypes prctl
        in child between fork and execvpe — orphan-prevention guarantee)
      - Linux-only (RuntimeError at module import on non-Linux)
      - spawn() safe for concurrent asyncio callers (internal lock)
      - on_exit fires exactly once per spawned process (even on crash)
    """

    async def spawn(
        self,
        name: str,
        argv: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | os.PathLike[str] | None = None,
        on_exit: Callable[[ExitInfo], Coroutine[Any, Any, None]] | None = None,
    ) -> ProcessHandle:
        """Fork + exec a sub-process under supervision.

        on_exit (if provided) is scheduled on the asyncio loop when the
        supervisor thread reaps the child via waitpid; receives an ExitInfo
        with the terminal-state record.

        Type note: on_exit must be Callable[..., Coroutine[Any, Any, None]],
        NOT Awaitable. asyncio.run_coroutine_threadsafe requires Coroutine
        specifically (loop scheduler needs suspend points); Awaitable is too
        broad. Any `async def` satisfies Coroutine.
        """
        ...

    async def kill(
        self,
        handle: ProcessHandle,
        *,
        signal: int = 15,  # signal.SIGTERM
        grace_seconds: float = 5.0,
    ) -> None:
        """Send signal to the process; escalate to SIGKILL after grace_seconds
        if still alive. Returns when the process is confirmed dead (or
        grace_seconds elapsed and SIGKILL was sent; on_exit fires
        asynchronously via the normal waitpid path).
        """
        ...


# ----------------------------------------------------------------------------
# Database surface (a1 owns; a2 consumes for plugin/registry persistence)
# ----------------------------------------------------------------------------


class Database(Protocol):
    """Async SQLite connection wrapper. Process singleton.

    Concrete: argus/db/__init__.py (W1 deliverable; not yet landed at encode
    time). aiosqlite-backed. Pragmas set at connection open: WAL +
    busy_timeout=5000 + synchronous=NORMAL + foreign_keys=ON.

    Sealed schema (per a1↔a2 convergence 2026-05-17, Surface 2 Q2):
      - sessions: registry of CC sessions; token_hash sha256 hex NOT NULL UNIQUE
      - audit_log: shared chronological event log; columns
        (id, ts, source, agent_id, plugin_id NULLABLE, event_type, details JSON);
        source IN ('core', 'plugin'); plugin-side rows set plugin_id (NULL
        agent_id); core-side rows set agent_id (NULL plugin_id)
      - retention_buckets: D17 retention policy state per managed object

    Schema migrations discovered from argus/db/migrations/ (a1 core) AND
    argus/plugin/migrations/ (a2 plugin tables); applied at daemon startup
    via _migrations meta-table tracking; idempotent re-apply.

    Singleton accessor: `from argus.db import get_db` (concrete; first call
    initializes connection + runs pending migrations). Not exposed from this
    contract module to avoid stub-vs-impl confusion.
    """

    async def execute(
        self, sql: str, params: Sequence[Any] = ()
    ) -> None:
        """Execute INSERT / UPDATE / DELETE / DDL. Returns when the statement
        completes. Positional params via tuple; named params via dict.

        Primary consumer from a2 side: audit_log INSERTs for plugin events
        (source='plugin', plugin_id=<manifest name>, event_type=<state-machine
        transition>, details=<JSON blob>).
        """
        ...

    async def fetch_one(
        self, sql: str, params: Sequence[Any] = ()
    ) -> aiosqlite.Row | None:
        """Execute SELECT; return the first row or None if no match."""
        ...

    async def fetch_all(
        self, sql: str, params: Sequence[Any] = ()
    ) -> list[aiosqlite.Row]:
        """Execute SELECT; return all rows as a list."""
        ...

    def transaction(self) -> AbstractAsyncContextManager[None]:
        """Begin/commit/rollback wrapped. Use:

            async with db.transaction():
                await db.execute(...)
                await db.execute(...)

        Raises on inner exception; rolls back automatically.
        """
        ...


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
