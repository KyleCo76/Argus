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
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Final, Literal, Protocol, TypedDict, Union

import aiosqlite
from pydantic import BaseModel, ConfigDict, Discriminator, Field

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

    Singleton accessor: `from artemis.db import get_db` (concrete; first call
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

ARTEMIS_CONTROL_SOCK_ENV: Final[str] = "ARTEMIS_CONTROL_SOCK"
"""Environment variable carrying the per-plugin control-plane UDS path.

The a2 supervisor creates + binds the UDS pre-spawn at
ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE.format(plugin_name=<name>), then passes this
env-var to the plugin process via a1.supervisor.spawn(env={...}). The plugin
reads this env-var on startup, connects back to the socket, and sends its
first REGISTER message — at which point a2's state machine fires
spawning → healthy.
"""

ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE: Final[str] = (
    "/run/artemis/plugins/{plugin_name}/control.sock"
)
"""Per-plugin control-plane Unix Domain Socket path template.

{plugin_name} substitutes the plugin's manifest [plugin].name field. The
parent directory /run/artemis/plugins/<plugin_name>/ must exist and be writable
by the daemon user before bind. The a2 supervisor owns the entire socket
lifecycle (create / bind / listen / accept / close); a1's supervisor is
socket-agnostic.
"""


class PluginSpawnEnv(TypedDict, total=False):
    """Environment-variable shape the a2 supervisor sets when spawning a plugin.

    Sealed entries (always set by the a2 supervisor):
      - ARTEMIS_CONTROL_SOCK: path to the per-plugin control-plane UDS
        (formatted from ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE)
      - PYTHONUNBUFFERED: '1' — stdio multiplexing safety per plan §Phase-A
        <mandatory>; prevents buffering deadlocks when supervisor drains stderr
        on line-delimited JSON framed plugin output

    Plugin-provided entries (from the manifest [plugin.env] section, if any)
    are merged on top of the sealed entries; sealed entries take precedence
    on key collision.
    """

    ARTEMIS_CONTROL_SOCK: str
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
#    ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE.format(plugin_name=<name>)
# 2. a2 supervisor calls a1.supervisor.spawn(name, argv, env={...PluginSpawnEnv...})
#    where argv is derived from manifest [plugin].entrypoint (a2-internal detail;
#    not part of this cross-sub-area contract — a1 sees it as opaque list[str])
# 3. Plugin process reads ARTEMIS_CONTROL_SOCK env, connects back to the UDS
# 4. Plugin sends REGISTER on the socket; a2 state machine transitions
#    spawning → healthy
# 5. If no REGISTER within manifest.lifecycle.spawning_timeout_seconds (default
#    SPAWNING_TIMEOUT_DEFAULT_SECONDS, range
#    [SPAWNING_TIMEOUT_MIN_SECONDS, SPAWNING_TIMEOUT_MAX_SECONDS]):
#    a2 state machine fires spawning → failed_backoff and calls
#    a1.supervisor.kill(handle); restart-with-backoff (1s → 2s → 4s cap 5min,
#    max 5/min → disabled) is owned by the state machine, not the supervisor.


# ============================================================================
# Phase B-owned section: state events + once-per-transition contract
# ============================================================================
# Sealed: 2026-05-17 by tl-sessions (post-approval by pm-argus). Locks the
# event-schema cross-surface contract for Phase B implementation workers
# (State-Observer, Hook-Injector, Drift-Detector) and downstream Phase D
# (TL-Lifecycle / Stalled-Detection) consumers. Changes require tl-sessions
# coordination with pm-argus before re-staging.
#
# Inviolable #2 (Stalled event emits ONCE per state transition; Kyle Note #1)
# is enforced at the schema level via SessionStalledEvent.transition_id —
# consumers deduplicate on (agent_id, transition_id); detector (Phase D)
# generates a stable ID for each stalled span and emits exactly once per span.
#
# Inviolable #4 (state_diverged fires only on >5s disagreement) is enforced
# at the schema level via StateDivergedEvent.divergence_duration_s ≥ 5.0.


# ----------------------------------------------------------------------------
# State event type aliases (used as Pydantic Literal narrowers)
# ----------------------------------------------------------------------------


PsLiveness = Literal["alive", "dead", "zombie"]
"""ps -t pane_tty observation states (per inviolable #4 hybrid authority)."""


HookSemantic = Literal[
    "PreToolUse",
    "PostToolUse",
    "Stop",
    "UserPromptSubmit",
    "Notification",
    "TodoWrite",
]
"""CC hook event keys (semantic state per inviolable #4 hybrid authority)."""


EventSource = Literal["ps-t", "hook", "drift-scan", "reconciliation"]
"""Provenance discriminator: which subsystem observed/emitted this event."""


# ----------------------------------------------------------------------------
# Discriminated state-event variants
# ----------------------------------------------------------------------------


class StateDivergedEvent(BaseModel):
    """Hybrid-authority disagreement: ps -t liveness vs hook semantic disagree
    for >5s. Per inviolable #4.

    Emitted by State-Observer when its disagreement-tracking window crosses
    5 seconds. Once emitted, the observer does NOT re-emit for the same
    contiguous divergence — a new event requires the states to re-agree at
    some point and then diverge again.
    """

    model_config = ConfigDict(strict=True, extra="forbid")
    event_type: Literal["state_diverged"]
    agent_id: str
    pane_tty: str
    observed_at: datetime
    source: EventSource
    ps_liveness: PsLiveness
    hook_semantic: HookSemantic
    divergence_started_at: datetime
    divergence_duration_s: float = Field(ge=5.0)
    """Seconds the divergence has persisted at observed_at. Must be >=5.0 per
    inviolable #4 (Pydantic ge=5.0 enforces at validation time)."""


class HooksDriftedEvent(BaseModel):
    """Drift-Detector observed Argus matcher groups missing from a claimed
    session's .claude/settings.json. Emitted alongside re-injection so the
    supervisor sees the recovery happen.

    `missing_matcher_groups` lists the CC hook event keys whose Argus entry
    was absent (e.g., user manually deleted "PreToolUse" matcher group from
    settings). Non-empty by definition — if no matcher groups are missing,
    no event is emitted.
    """

    model_config = ConfigDict(strict=True, extra="forbid")
    event_type: Literal["hooks_drifted"]
    agent_id: str
    pane_tty: str | None
    observed_at: datetime
    source: EventSource
    missing_matcher_groups: list[str] = Field(min_length=1)
    """CC hook event keys (e.g., ['PreToolUse', 'Stop']) whose Argus
    matcher-group entry was absent. Non-empty by definition."""
    reinjected: bool
    """True if re-injection completed at observed_at; False if this is a
    scan-only emission (e.g., dry-run mode)."""
    reinjected_at: datetime | None
    """Timestamp re-injection completed; None if reinjected=False."""


class SessionStalledEvent(BaseModel):
    """Session-stalled signal. SCHEMA-ONLY CONTRACT in Phase B; detector
    ships in Phase D per plan §B guidance line 273.

    Inviolable #2 (Kyle Note #1) enforcement: consumers deduplicate on
    (agent_id, transition_id). Detector generates a stable transition_id at
    the moment the session enters the stalled state and emits EXACTLY ONE
    SessionStalledEvent with that transition_id. If the session leaves
    stalled (e.g., UserPromptSubmit fires) and later re-enters stalled, the
    detector generates a NEW transition_id and emits ONE new event. No
    re-firing within a contiguous stalled span.
    """

    model_config = ConfigDict(strict=True, extra="forbid")
    event_type: Literal["session_stalled"]
    agent_id: str
    pane_tty: str | None
    observed_at: datetime
    source: EventSource
    stalled_started_at: datetime
    threshold_used_s: int = Field(gt=0)
    """Role-configurable threshold used by the detector to fire (PM / TL /
    Specialist / Worker default 60s; CEO off; Errand N/A). Recorded for
    audit transparency; detector reads role from registry."""
    transition_id: str = Field(min_length=1)
    """Stable identifier for this stalled span. Consumers deduplicate on
    (agent_id, transition_id) to honor inviolable #2 (once per transition)."""
    role: str
    """Agent role at observation time (e.g., 'tl', 'worker'). Recorded for
    audit; detector may apply different thresholds per role."""


# ----------------------------------------------------------------------------
# Discriminated union — single source of truth for state event deserialization
# ----------------------------------------------------------------------------


StateEvent = Annotated[
    Union[StateDivergedEvent, HooksDriftedEvent, SessionStalledEvent],
    Discriminator("event_type"),
]
"""Discriminated union over all Phase B state events.

Use with `pydantic.TypeAdapter(StateEvent)` for deserialization from JSON
payloads stored in `session_state_events.payload` (see migration
0002_session_state.sql).
"""


# ============================================================================
# Phase F-owned section: plugin extension contracts (aggregator + events +
# middleware + hook contributions + Phase E router-gate stub)
# ============================================================================
# Sealed: 2026-05-18 by tl-plugin-foundation (post-approval by pm-argus).
# Locks the Phase F contract surface that implementation workers (F.2
# aggregator / F.3 events+middleware / F.4 hook_contributions) consume.
# Changes require tl-plugin-foundation coordination with pm-argus before
# re-staging.
#
# Cross-phase notes:
#   - HOOK_CONTRIBUTIONS_UPDATED is IN-PROCESS F→B (both modules live in the
#     same daemon Starlette process); NOT a control-plane wire RPC.
#     argus/plugin/control_plane_messages.py is sealed at Phase A.a2 and
#     is NOT extended by Phase F.
#   - HookContributionEntry shape is PROVISIONAL until joint design memo
#     between tl-plugin-foundation + tl-sessions seals event_key enum, entries
#     shape, merge semantics, Option B path-prefix discipline for plugin
#     scripts, priority-sort responsibility, and injector.py API extension
#     (memo path: comms/2026-05-18-tl-plugin-foundation-tl-sessions-hook-
#     contributions-schema-memo.md). F.4 worker consumes the sealed memo
#     output; F.1 lands the TypedDict skeleton.
#   - RouterGate is a STUB contract for Phase E (Cross-Session Permissions),
#     not yet built. F's aggregator threads every prefixed-tool dispatch
#     through RouterGate.check(); the stub implementation returns True
#     (open). CR-F item 10's permission-bypass CI test wires through the
#     stub so when E lands the test exercises the real boundary.
#
# Sealed implementation invariants on every concrete implementation:
#   - PluginAggregator is SDK-client-per-plugin via mcp.client.session.
#     ClientSession (CEO-approved Phase 2→3 sealed decision) — NOT a shallow
#     byte-router. Tools/resources discovered via list_tools / list_resources;
#     prefixed name = `${plugin_name}_${tool_name}` matching CC's
#     `mcp__<server>__<tool>` convention.
#   - Plugins NEVER have ambient authority — every prefixed-tool dispatch
#     calls RouterGate.check(caller_context, prefixed_tool_name) BEFORE
#     forwarding through the client session.
#   - Plugin disappearance (lifecycle transition out of `healthy`) removes
#     prefixed tools/resources within one health-check cycle; pending calls
#     return PLUGIN_UNAVAILABLE.
#   - Stdio multiplexing safety (drain stderr, PYTHONUNBUFFERED=1, SDK
#     stdio_client) per Phase A <mandatory>.


# ----------------------------------------------------------------------------
# Plugin tool/resource name-prefixing convention (Category A)
# ----------------------------------------------------------------------------


PLUGIN_TOOL_NAME_PREFIX_SEP: Final[str] = "_"
"""Separator between plugin name and tool name in the aggregator's re-export.

A plugin's tool `foo` from manifest `[plugin].name = "workforce"` is re-exported
on the daemon's primary MCP surface as `workforce_foo`. This matches CC's
existing `mcp__<server>__<tool>` convention so the orchestration layer's
mental model is consistent. The corresponding CC-side name (added by CC
client SDK) would be `mcp__artemis__workforce_foo` when Artemis itself is the
MCP server CC connects to.
"""


# ----------------------------------------------------------------------------
# CallerContext — sealed-shape input to RouterGate.check()
# ----------------------------------------------------------------------------


class CallerContext(TypedDict):
    """Sealed caller-context threaded through every plugin tool invocation.

    The daemon constructs a CallerContext when it receives an MCP tool call
    bound for a prefixed (`${plugin_name}_${tool_name}`) target. The
    aggregator passes the CallerContext to RouterGate.check() BEFORE
    forwarding through the plugin's stored ClientSession. On a True result,
    the aggregator forwards the call with the verified context attached so
    the plugin can (optionally) honor it for its own internal logic — but
    the plugin cannot escalate.

    Phase E (NOT yet built) owns enforcement: HMAC-signing the context at
    issue time, verifying signature in RouterGate.check(), rejecting on
    tamper. F.1 lands the shape; E's TL will refine signature fields when
    E spawns.

    Fields (all REQUIRED):
      - caller_session_id: stable identifier for the CC session originating
        the call (registry-bound; from argus/db/migrations/0001 sessions
        table token_hash lookup at request time).
      - caller_role: role enum at observation time ('ceo', 'pm', 'tl',
        'specialist', 'worker', 'errand'); informational; E may apply
        per-role permission policy.
      - target_plugin_id: the `${plugin_name}` extracted from the prefixed
        tool name being dispatched (parsed by the aggregator before the
        check call).
      - issued_at: Unix timestamp (seconds, float) when the daemon
        constructed this context. E may enforce a TTL.
      - hmac_signature: hex-encoded HMAC-SHA256 of (session_id || role ||
        target_plugin_id || issued_at) keyed by the daemon's session
        signing key. PHASE F STUB: aggregator passes the empty string;
        RouterGate.check() ignores the field. PHASE E: aggregator computes,
        RouterGate verifies.
    """

    caller_session_id: str
    caller_role: str
    target_plugin_id: str
    issued_at: float
    hmac_signature: str


# ----------------------------------------------------------------------------
# RouterGate Protocol (Phase E stub contract — sealed downstream input)
# ----------------------------------------------------------------------------


class RouterGate(Protocol):
    """Permission gate at the aggregator's call-dispatch boundary.

    F.1 lands this Protocol as the SEALED CONTRACT for Phase E (Cross-
    Session Permissions). Phase E is NOT yet built; F's aggregator uses
    a stub implementation that returns True for every check (open
    permission model). When Phase E spawns, its TL implements this Protocol
    in argus/permissions/router_gate.py with HMAC verification + per-role
    policy + tamper rejection.

    CR-F item 10 (permission-bypass CI test) verifies the stub call-path:
    a stub plugin tool is dispatched; the test asserts RouterGate.check()
    is invoked exactly once per prefixed dispatch with the correct
    CallerContext fields. When E lands, the same test asserts denial on
    tampered context.

    Sealed invariants on every concrete implementation:
      - check() is the SINGLE HOT PATH — every prefixed-tool invocation.
        Implementations MUST be sync (no async I/O), constant-time on the
        happy path, and side-effect-free (no logging on success — only on
        denial, for audit).
      - check() is called BEFORE the aggregator forwards through the
        plugin's stored ClientSession. On False, the aggregator does NOT
        forward; the caller receives a PERMISSION_DENIED error.
      - check() is called with the EXACT CallerContext the daemon
        constructed at request entry — implementations MUST NOT mutate the
        context (forwarding-fidelity invariant; CR-F risk #3).
    """

    def check(
        self,
        caller_context: CallerContext,
        prefixed_tool_name: str,
    ) -> bool:
        """Return True if the call should be forwarded; False to deny.

        Args:
          caller_context: sealed-shape per CallerContext TypedDict;
            HMAC-signed by the daemon at request entry (Phase E enforces
            signature; F stub ignores).
          prefixed_tool_name: full prefixed name like `workforce_dispatch`
            (the `${plugin_name}_${tool_name}` form). Implementations may
            split on PLUGIN_TOOL_NAME_PREFIX_SEP for per-plugin or per-tool
            policy.

        Returns:
          True to allow forwarding; False to deny (aggregator emits
          PERMISSION_DENIED).
        """
        ...


# ----------------------------------------------------------------------------
# PluginAggregator Protocol (Category A — SDK-client-per-plugin)
# ----------------------------------------------------------------------------


class PluginAggregator(Protocol):
    """SDK-client-per-plugin aggregator. Re-exports plugin MCP tools/resources
    on the daemon's primary MCP surface.

    Concrete: argus/plugin/aggregator.py (F.2 deliverable).

    Sealed invariants:
      - Opens `mcp.client.session.ClientSession` per healthy plugin via the
        plugin's stdio (or socket per manifest). NOT a shallow byte-router
        (CEO-approved Phase 2→3 sealed decision).
      - On healthy transition: calls list_tools() + list_resources() on the
        plugin's session; registers prefixed tools/resources on the
        daemon's MCP surface.
      - On transition out of healthy: removes prefixed tools/resources
        within one health-check cycle; pending in-flight calls return
        PLUGIN_UNAVAILABLE.
      - Every dispatch call passes through RouterGate.check() BEFORE
        forwarding through the stored ClientSession. On deny, returns
        PERMISSION_DENIED without forwarding.
      - Stdio multiplexing safety: relies on SDK `stdio_client`; drains
        plugin stderr; sets PYTHONUNBUFFERED=1 in plugin env (already done
        by artemis._interfaces.PluginSpawnEnv at supervisor spawn time).
    """

    async def on_plugin_healthy(
        self,
        plugin_id: str,
        client_session: Any,  # mcp.client.session.ClientSession; opaque, no SDK import here
    ) -> None:
        """Called by the state machine when a plugin transitions to healthy.

        The aggregator stores the client_session, calls list_tools() and
        list_resources(), and registers prefixed tools/resources on the
        daemon's MCP surface. plugin_id is the manifest [plugin].name field.

        client_session is typed Any here to avoid importing
        mcp.client.session in this contract module — the concrete
        aggregator imports the real type and shadows the annotation.
        """
        ...

    async def on_plugin_unhealthy(
        self,
        plugin_id: str,
    ) -> None:
        """Called by the state machine when a plugin transitions OUT of
        healthy (to draining / failed_backoff / disabled).

        The aggregator removes the plugin's prefixed tools/resources from
        the daemon's MCP surface within one health-check cycle. Pending
        in-flight calls into this plugin's prefixed names complete with
        PLUGIN_UNAVAILABLE (the aggregator's dispatch path checks the
        stored session map on each call).
        """
        ...

    async def dispatch_tool_call(
        self,
        prefixed_tool_name: str,
        arguments: dict[str, Any],
        caller_context: CallerContext,
    ) -> dict[str, Any]:
        """Dispatch an MCP tool call to the originating plugin via stored
        ClientSession. Single hot path; RouterGate.check() enforced before
        forwarding.

        On RouterGate denial: returns a structured PERMISSION_DENIED error
        envelope (shape per MCP SDK conventions); does NOT forward.

        On plugin-unavailable (transition-out happened while call was in
        flight): returns PLUGIN_UNAVAILABLE error envelope.

        On plugin-side error: forwards the error envelope from the plugin's
        ClientSession verbatim (no error transformation in v1).

        prefixed_tool_name is the `${plugin_id}_${tool}` form; the
        aggregator splits on PLUGIN_TOOL_NAME_PREFIX_SEP to identify the
        target plugin.
        """
        ...


# ----------------------------------------------------------------------------
# EventBus Protocol (Category B — lifecycle event pub/sub)
# ----------------------------------------------------------------------------


class EventBus(Protocol):
    """Lifecycle event pub/sub for plugins. Argus publishes events on the
    control plane; plugins subscribe to topics they care about.

    Concrete: argus/plugin/events.py (F.3 deliverable).

    Wire protocol: SUBSCRIBE_EVENT (plugin → daemon, registers a topic),
    EVENT_BROADCAST (daemon → plugin, fan-out). Wire-message schemas
    already exist in argus/plugin/control_plane_messages.py as Phase A.a2
    stubs; F.3 implements handlers in argus/plugin/control_plane.py.

    Stateless from Argus's perspective — a plugin crash + restart needs to
    re-subscribe (no replay buffer in v1).

    Sealed invariants:
      - subscribe() is idempotent on (plugin_id, event_topic).
      - broadcast() fans out to ALL subscribers matching event_topic; ordering
        across subscribers is unspecified (fan-out is concurrent).
      - Slow subscribers do NOT stall siblings — fan-out is per-subscriber
        with independent control-plane send buffers; backpressure on one
        subscriber drops events for that subscriber (with WARN log), never
        blocks others.
      - Topic naming convention: dotted-lowercase strings matching the
        existing state-event vocabulary where applicable (e.g.,
        'session_started', 'session_stalled', 'state_diverged',
        'primary_lost', 'errand_dispatched'). Plugins may subscribe to
        topics they invent; the daemon does NOT validate topic names
        against an enum.
    """

    def subscribe(
        self,
        plugin_id: str,
        event_topic: str,
    ) -> None:
        """Register plugin_id as a subscriber for event_topic. Idempotent —
        repeat calls do NOT duplicate subscriptions. The plugin must have an
        open control-plane connection; broadcast() targets only currently-
        connected subscribers."""
        ...

    def unsubscribe(
        self,
        plugin_id: str,
        event_topic: str | None = None,
    ) -> None:
        """Remove plugin_id's subscriptions. If event_topic is None, removes
        ALL subscriptions for the plugin (typically called on plugin
        transition out of healthy). Idempotent on missing subscriptions."""
        ...

    async def broadcast(
        self,
        event_topic: str,
        event_data: dict[str, Any],
    ) -> None:
        """Fan out an event to all current subscribers of event_topic.
        Concurrent dispatch; per-subscriber backpressure on slow consumers
        (drop with WARN, do NOT block fan-out). event_data is JSON-
        serializable; the daemon adds the broadcast timestamp at send."""
        ...


# ----------------------------------------------------------------------------
# MiddlewareChain Protocol (Category C — request/reply middleware)
# ----------------------------------------------------------------------------


class MiddlewareChain(Protocol):
    """Plugin-registered middleware that intercepts MCP tool calls before/
    after dispatch. Chain ordering: manifest `lifecycle.priority` (lower
    runs earlier) then registration order (tie-breaker).

    Concrete: argus/plugin/middleware.py (F.3 deliverable).

    Wire protocol: MIDDLEWARE_REGISTER (plugin → daemon, declares middleware
    with priority + capability_filters), MIDDLEWARE_INVOKE (daemon → plugin,
    delivers request to a middleware position), MIDDLEWARE_REPLY (plugin →
    daemon, returns result/error/short-circuit signal). Wire-message
    schemas already exist in argus/plugin/control_plane_messages.py as
    Phase A.a2 stubs; F.3 implements handlers.

    Sealed invariants:
      - Per-middleware INVOKE has its own independent timeout (default 2s);
        a slow middleware blocks its OWN chain position but cannot stall
        siblings or the chain as a whole — on timeout, the chain skips the
        slow middleware with WARN log and continues.
      - Middleware can observe (read request/response), mutate (modify
        request before forward, modify response before return), or
        short-circuit (return a response without forwarding through the
        chain tail). Short-circuit is signaled by MIDDLEWARE_REPLY with a
        `result` populated and `error=None`; the chain returns that result
        immediately without invoking remaining middleware.
      - capability_filters narrows which tool dispatches the middleware
        sees — e.g., a middleware that only observes `workforce_*` tools
        would register with filters `["workforce_*"]`. Empty filters list
        = match all dispatches.
    """

    def register_middleware(
        self,
        plugin_id: str,
        middleware_id: str,
        priority: int,
        capability_filters: list[str],
    ) -> None:
        """Register a middleware position in the chain. priority is the
        manifest lifecycle.priority (0–100; 50 default; lower runs earlier);
        registration order breaks priority ties. middleware_id is the
        plugin's per-middleware identifier (plugins may register multiple
        middleware positions). Idempotent on (plugin_id, middleware_id)."""
        ...

    def unregister_middleware(
        self,
        plugin_id: str,
        middleware_id: str | None = None,
    ) -> None:
        """Remove a middleware. If middleware_id is None, removes ALL
        middleware for the plugin (typically called on plugin transition
        out of healthy). Idempotent on missing registrations."""
        ...

    async def invoke_chain(
        self,
        prefixed_tool_name: str,
        request_ctx: dict[str, Any],
    ) -> dict[str, Any]:
        """Walk the registered chain for a given tool dispatch. Returns the
        final response after all matching middleware have run (or the
        short-circuit response if any middleware short-circuited). Per-
        middleware INVOKE has independent timeout; chain continues past
        timeouts."""
        ...


# ----------------------------------------------------------------------------
# HookContributionEntry — SEALED shape (joint memo concurrence 2026-05-18)
# ----------------------------------------------------------------------------


class HookContributionEntry(TypedDict):
    """Single plugin-contributed matcher group for one CC hook event key.

    Shape mirrors CC's native settings.json matcher-group shape, with
    plugin_id + priority added for Argus's tracking. All 4 fields required.

    Sealed by joint design memo concurrence 2026-05-18 between
    tl-plugin-foundation and tl-sessions:
      - comms/2026-05-18-tl-plugin-foundation-tl-sessions-hook-contributions-schema-memo.md
      - comms/2026-05-18-tl-sessions-reply-hook-contributions-schema-memo.md
    PM-Argus seal approval at this commit's path-a TypedDict refinement.

    Consumed by B's Hook-Injector via Option A inject_hooks API extension
    (`plugin_entries_by_event_key: dict[event_key, list[HookContributionEntry]]`
    kwarg added in B-side worker amendment).
    """

    plugin_id: str
    """Source plugin's manifest [plugin].name field. Used by injector to
    identify removable entries on plugin transition out of healthy."""

    priority: int
    """From plugin's manifest [lifecycle].priority (0-100; 50 default).
    Aggregator sorts entries[] ascending by priority + plugin_id tie-break
    before emitting; consumer trusts input order."""

    matcher: str
    """CC matcher string. Empty string = match all tools (most common).
    Tool-name patterns allowed (CC SDK convention)."""

    hooks: list[dict[str, str]]
    """Hook entries in CC's native shape — list of {"type": "command",
    "command": <absolute_script_path>} dicts. Absolute script paths
    MUST conform to Option B sub-namespacing discipline:
    `${ARTEMIS_PROJECT_DIR}/hooks/artemis-${plugin_id}-${script_label}.sh`.
    F.4 aggregator validates conformance at the call-dispatch boundary;
    non-conforming entries rejected with ESCALATION-level log."""


# ----------------------------------------------------------------------------
# HookContributionAggregator Protocol (Category F — manifest aggregation)
# ----------------------------------------------------------------------------


class HookContributionAggregator(Protocol):
    """Collects hook_contributions from manifest across all healthy plugins;
    sorts by lifecycle.priority; emits HOOK_CONTRIBUTIONS_UPDATED to B's
    Hook-Injector consumer in-process.

    Concrete: argus/plugin/hook_contributions.py (F.4 deliverable; gated on
    joint memo seal).

    Sealed invariants:
      - In-process emit only (NOT a control-plane wire RPC); the consumer
        is the daemon-local HookContributionConsumer. F.4 worker wires F's
        aggregator to B's injector.py via a small adapter (function or
        thin wrapper class implementing HookContributionConsumer) — exact
        shape sealed by joint memo.
      - Recompute happens on:
          (1) plugin transition INTO healthy (new contributions land)
          (2) plugin transition OUT of healthy (contributions removed)
          (3) hot-reload manifest change (F.5 / out-of-scope for v1)
      - For each event_key, the aggregator builds a sorted list of
        HookContributionEntry, sorted by (priority, plugin_id) ascending
        — priority is primary; plugin_id breaks ties deterministically.
      - emit() is called PER event_key on change; consumer is responsible
        for idempotent merge into settings.json (B's injector handles
        atomic temp+rename).
    """

    def register_consumer(
        self,
        consumer: "HookContributionConsumer",
    ) -> None:
        """Register the in-process consumer (typically B's Hook-Injector
        wrapper). Single-consumer model in v1; calling twice REPLACES the
        previous consumer (no fan-out)."""
        ...

    async def on_plugin_healthy(
        self,
        plugin_id: str,
        manifest_hook_contributions: dict[HookSemantic, list[HookContributionEntry]],
    ) -> None:
        """Called by the state machine when a plugin transitions to
        healthy. The aggregator stores the plugin's contributions, sorts
        the aggregate per event_key, and emits HOOK_CONTRIBUTIONS_UPDATED
        for every affected event_key.

        manifest_hook_contributions is the mapping from each CC hook
        event_key (HookSemantic Literal from Phase B) to its list of
        HookContributionEntry items extracted from the plugin's manifest
        HookContributionsCapability.details. The HookContributionEntry
        TypedDict itself carries no event_key field; the dict key here
        is the source of truth for event-key association."""
        ...

    async def on_plugin_unhealthy(
        self,
        plugin_id: str,
    ) -> None:
        """Called by the state machine when a plugin transitions OUT of
        healthy. The aggregator removes the plugin's contributions, re-sorts
        the aggregate, and emits HOOK_CONTRIBUTIONS_UPDATED for every
        affected event_key (entries[] may shrink to empty for some keys)."""
        ...


# ----------------------------------------------------------------------------
# HookContributionConsumer Protocol (Category F downstream — B's surface)
# ----------------------------------------------------------------------------


class HookContributionConsumer(Protocol):
    """Downstream consumer of HookContributionAggregator's emit. Implemented
    by Phase B's Hook-Injector (or a wrapper around it; exact form sealed
    by joint memo).

    F's hook_contributions.py emits per-event_key updates; the consumer
    merges into managed-session .claude/settings.json under Option B path
    prefix. B's injector.py is the SOLE WRITER of settings.json matcher
    groups — F NEVER writes settings.json directly (inviolable #7).

    Sealed invariants:
      - on_contributions_updated() is called PER event_key on change; the
        consumer is responsible for the merge transaction (atomic
        temp+rename via injector.py's _atomic_write_json).
      - entries[] is sorted by the aggregator (priority asc, plugin_id
        tie-breaker); consumer applies in that order.
      - Empty entries[] means "no plugin contributions for this event_key"
        — the consumer should clean up plugin matcher groups for this key
        while preserving Argus canonical + user groups.
    """

    async def on_contributions_updated(
        self,
        plugin_id: str,
        event_key: HookSemantic,
        entries: list[HookContributionEntry],
    ) -> None:
        """Called by F's HookContributionAggregator when aggregate
        contributions for an event_key change.

        plugin_id identifies the plugin whose transition triggered the
        recompute (informational; the consumer may audit-log the trigger
        source). event_key is one of the 6 sealed CC hook event keys
        (HookSemantic Literal). entries[] is the full sorted aggregate
        for event_key across ALL currently-healthy plugins, not a delta —
        the consumer replaces its prior plugin-contributions state for
        this event_key with the new entries[]."""
        ...


# ============================================================================
# Phase G-owned section: Hermes consumer integration contracts
# ============================================================================
# Sealed: 2026-05-18 by tl-hermes-integration (post-PM-Argus bootstrap-ack).
# Locks the Phase G contract surface that implementation workers (G2
# inbox_state / G1 admin_socket_client / G3 event_rebroadcast / G4
# reconciliation) consume. Changes require tl-hermes-integration
# coordination with pm-argus before re-staging.
#
# Cross-phase notes:
#   - InboxState is daemon-internal-only in v1. The MCP resource handler
#     (mcp://sessions/{agent_id}/inbox) is wired by PM-Argus's path-a
#     follow-up post-G land; the handler reads via get_state but does
#     NOT export the aggregator instance outside the daemon process.
#   - Permission-gating on the inbox MCP resource is a Phase E STUB
#     (returns True). When E lands, the gate call-site in mcp_server.py
#     replaces the stub with router_gate.check() — matches F's
#     _OpenRouterGate pattern (sealed at F.2 / commit 02932ff).
#   - v1 Argus is a CONSUMER, not a mediator. send_message remains a
#     Hermes-native MCP tool on the per-session Hermes sidecar; Argus
#     does NOT proxy outgoing messages. No outgoing-Hermes code path
#     in any Phase G module. CR-G item 7 verifies this structurally.
#
# Sealed implementation invariants on every concrete implementation:
#   - InboxState aggregator methods are synchronous (no `async def`);
#     callers are on the single daemon event loop and cooperative
#     safety is sufficient.
#   - `unread` is floored at 0 on decrement (handles MESSAGE_READ
#     arriving before its MESSAGE_SENT — mid-stream-start case).
#   - recent_msg_ids is FIFO-capped (cap defined in the concrete module);
#     the Protocol does NOT specify cap value to allow future tuning
#     without Protocol churn.
#   - Hermes is canonical on reconcile conflict; the aggregator does
#     NOT push back.


# ----------------------------------------------------------------------------
# InboxStateRecord TypedDict (D19 shape)
# ----------------------------------------------------------------------------


class InboxStateRecord(TypedDict):
    """The D19-sealed inbox-state shape exposed by the
    mcp://sessions/{agent_id}/inbox resource. All timestamps are Unix
    epoch seconds (float). JSON-serializable for direct MCP resource
    return.

    Fields:
      - unread: count of MESSAGE_SENT events targeting this agent minus
        MESSAGE_READ events originated by this agent (floored at 0).
      - last_sent_at: Unix timestamp of the most recent MESSAGE_SENT
        targeting this agent, or None if no MESSAGE_SENT seen.
      - last_read_at: Unix timestamp of the most recent MESSAGE_READ
        originated by this agent, or None if no MESSAGE_READ seen.
      - recent_msg_ids: FIFO-capped list of msg_ids most recently sent
        to this agent (cap defined in the concrete aggregator module).
    """

    unread: int
    last_sent_at: float | None
    last_read_at: float | None
    recent_msg_ids: list[str]


# ----------------------------------------------------------------------------
# InboxState Protocol (per-agent inbox state aggregator)
# ----------------------------------------------------------------------------


class InboxState(Protocol):
    """Per-agent inbox state aggregator. Argus consumes Hermes admin-
    socket events (MESSAGE_SENT, MESSAGE_READ) and aggregates the D19
    shape per agent_id for MCP-resource exposure.

    Concrete: argus/hermes/inbox_state.py (G.2 deliverable).

    Reconciled every 60s by argus/hermes/reconciliation.py (G.4) against
    Hermes's authoritative snapshot via the extended `agent-queue` admin
    RPC (Hermes-side coordination scope — extends current agent-queue
    response with `unread`, `last_sent_at`, `last_read_at` fields).

    Sealed invariants:
      - Methods are synchronous; callers are on the single daemon event
        loop.
      - unread is floored at 0.
      - recent_msg_ids is FIFO-capped (cap defined in the concrete
        module).
      - get_state for an unknown agent returns a zero-state record (NOT
        None); the MCP resource handler always gets a well-formed shape.
      - reconcile replaces internal state with the snapshot (Hermes is
        canonical) and returns the drift count.
    """

    def record_message_sent(
        self,
        target: str,
        msg_id: str,
        sender: str,
        at: float,
    ) -> None:
        """Called by G3 event_rebroadcast on inbound MESSAGE_SENT events.
        Updates target's unread/last_sent_at/recent_msg_ids."""
        ...

    def record_message_read(
        self,
        reader: str,
        msg_id: str,
        read_at: float,
    ) -> None:
        """Called by G3 event_rebroadcast on inbound MESSAGE_READ events.
        `reader` is the originator (agent who called read_message — the
        recipient who read). Decrements reader's unread (floored at 0);
        updates reader's last_read_at."""
        ...

    def get_state(self, agent_id: str) -> InboxStateRecord:
        """Return the D19-shape inbox state for agent_id. Unknown agent
        returns a fresh zero-state record (NOT None)."""
        ...

    def reconcile(
        self,
        agent_id: str,
        snapshot: InboxStateRecord,
    ) -> int:
        """Replace internal state for agent_id with the Hermes-authoritative
        snapshot and return the drift count (0 = no drift; ≥1 = drift)."""
        ...


# ----------------------------------------------------------------------------
# AdminSocketClient Protocol (Hermes admin REP socket consumer)
# ----------------------------------------------------------------------------


class AdminSocketClient(Protocol):
    """ZMQ REQ client connecting to Hermes orchestrator-daemon admin
    socket at ipc:///run/orchestrator/admin.ipc. Polls existing
    `audit-query` + `agent-list` admin RPCs at a 1-5s cadence; emits
    typed events through registered callbacks.

    Concrete: argus/hermes/admin_socket_client.py (G.1 deliverable).

    Sealed invariants (do NOT relax):
      - Reconnect-with-backoff: 1s → 2s → 4s → ... cap 30s; NEVER gives
        up (per plan §G mandatory).
      - One REQ socket + one asyncio task per client instance.
      - Callbacks are async (`async def callback(event_kind, event_data)`);
        per-callback exceptions are logged WARN + dropped (cooperative).
      - Event kinds emitted: 'audit:MESSAGE_SENT', 'audit:MESSAGE_READ',
        'audit:AGENT_REGISTERED', 'audit:AGENT_UNREGISTERED',
        'admin_socket:disconnected', 'admin_socket:reconnected'.
      - Client-side dedupe via trace_id (bounded set); per-agent
        timestamp cursor advances on each processed record.
    """

    def register_callback(
        self,
        callback: Callable[[str, dict[str, Any]], Awaitable[None]],
    ) -> None:
        """Register an event callback. Idempotent on same reference.
        Callback receives (event_kind, event_data); see concrete module
        docstring for event_kind enumeration."""
        ...

    def unregister_callback(
        self,
        callback: Callable[[str, dict[str, Any]], Awaitable[None]],
    ) -> None:
        """Remove a previously-registered callback. Idempotent on
        missing."""
        ...

    async def start(self) -> None:
        """Start the polling task. Idempotent on double-start. Does NOT
        raise on initial connection failure — backoff handles it."""
        ...

    async def stop(self) -> None:
        """Stop the polling task; close socket + context. Idempotent."""
        ...

    def is_healthy(self) -> bool:
        """Returns True iff Phase G consumer is healthy.

        Semantic: Phase G admin-socket consumer is connected to daemon AND
        Signal B subscription is functional. Narrower than mere daemon-
        reachability — matches sealed plan §H line 878 contract.
        """
        ...

    async def pull_inbox_snapshot(
        self,
        agent_id: str,
    ) -> InboxStateRecord:
        """Pull a D19-shape inbox snapshot for agent_id via Hermes's
        `agent-queue` admin RPC. Lock-protected internally via G1's
        _socket_lock; callers just await without external locking.
        Raises ZMQError / asyncio.TimeoutError on transient socket failure —
        G4 caller skips the agent for this tick on such errors.

        Hermes-side stub: `unread`, `last_sent_at`, `last_read_at` default
        to (0, None, None) until PM-Hermes agent-queue extension PR lands;
        `recent_msg_ids` is fully populated from current handler."""
        ...
