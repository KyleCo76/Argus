"""Request/reply middleware chain for Argus Phase F Category C.

Plugins MIDDLEWARE_REGISTER positions in the chain; daemon dispatches MCP
tool calls through the chain via MIDDLEWARE_INVOKE → MIDDLEWARE_REPLY
request/reply on the control plane (each invoke gated by an independent
timeout). Chain ordering: (manifest lifecycle.priority asc, registration
order asc). Middleware can observe, mutate, or short-circuit.

Per-middleware timeout (sealed invariant): a slow middleware blocks its OWN
chain position but cannot stall siblings — on timeout, the chain logs WARN,
skips the slow position (request_ctx passed through unchanged), and
continues to the next position.

Short-circuit: middleware's MIDDLEWARE_REPLY with result populated AND
error=None signals short-circuit; chain returns that result immediately
without invoking remaining positions or the downstream aggregator dispatch.

capability_filters: list[str] of glob patterns matched against the
prefixed_tool_name; non-matching middleware are skipped entirely (no
timeout cost). Empty filters list = match all.

Wire-protocol integration: argus/plugin/control_plane.py currently stubs
the MiddlewareRegisterMessage handler (logs + empty success response at
lines 289-300). The path-a follow-up wiring commit (PM-Argus's scope)
rewires to call `middleware_chain.register_middleware(...)`. The
MIDDLEWARE_INVOKE send path (currently using private `_send_request`)
may need a small public wrapper added to ControlPlaneServer; PM-Argus's
2026-05-18 ack noted this assessment is post-F.3-land. Until then, this
module is daemon-side only with no plugin-side registrations wired in.

Sealed invariants (do NOT relax without TL + PM coordination):
  - Chain ordering by (priority asc, registration_order asc) — stable.
  - Per-middleware independent timeout (default 2s); slow → WARN-skip,
    NEVER stall chain.
  - Short-circuit on MIDDLEWARE_REPLY.result populated + error=None.
  - capability_filters glob match (fnmatch); empty = match all.
  - Mutations serialized: each middleware's output is next's input.
"""

from __future__ import annotations

import asyncio
import fnmatch
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from artemis._interfaces import MiddlewareChain  # noqa: F401  (Protocol; reference only)

_log = logging.getLogger(__name__)


# ============================================================================
# Sealed constants
# ============================================================================


DEFAULT_MIDDLEWARE_TIMEOUT_S: float = 2.0
"""Default per-middleware INVOKE timeout (seconds). Sealed v1; v2 may
allow per-middleware manifest override via lifecycle.middleware_timeout_s."""


# ============================================================================
# Callback type — injected at construction; bound by path-a wiring to each
# plugin's ControlPlaneServer middleware-invoke send mechanism
# ============================================================================


PluginInvokeCallback = Callable[
    [str, str, dict[str, Any], float],
    Awaitable[dict[str, Any]],
]
"""Per-plugin async middleware-invoke callback. Signature:
(plugin_id, middleware_id, request_ctx, timeout_seconds) -> awaitable
MIDDLEWARE_REPLY-shape dict with keys {result: dict, error: str|None}.

The path-a follow-up wiring closes a per-plugin callback over each plugin's
ControlPlaneServer's middleware-invoke send method (eventually a public
wrapper around _send_request; PM-Argus to assess post-F.3-land). On
asyncio.TimeoutError (per-middleware timeout exceeded), the callback raises;
the chain catches + WARN-logs + skips.

Implementation note: each plugin has its own ControlPlaneServer + UDS;
per-plugin invoke isolation ensures one plugin's socket backpressure does
NOT affect other plugins' chain positions."""


# ============================================================================
# _MiddlewareEntry — per-position registry record
# ============================================================================


@dataclass(frozen=True)
class _MiddlewareEntry:
    """Internal registry record for one middleware position.

    Frozen for immutability and future set-membership support (v2). The
    capability_filters field uses tuple[str, ...] so the dataclass remains
    hashable; callers pass list[str] and the registry converts at insertion.
    Equality + hashing on (plugin_id, middleware_id) are the semantics
    that matter for de-dup; the dict key handles that directly."""

    plugin_id: str
    middleware_id: str
    priority: int
    capability_filters: tuple[str, ...] = field(default_factory=tuple)
    registration_order: int = 0
    """Monotonic counter assigned at register_middleware() time. Tie-breaker
    for chain ordering when two middleware share the same priority."""


# ============================================================================
# MiddlewareChainImpl — concrete chain (implements MiddlewareChain Protocol)
# ============================================================================


class MiddlewareChainImpl:
    """Concrete request/reply middleware chain. Implements
    artemis._interfaces.MiddlewareChain structurally.

    Single instance per daemon process; per-plugin state lives in internal
    registry keyed by (plugin_id, middleware_id) pairs.

    Lifecycle integration:
      - On plugin healthy transition (path-a wiring): supervisor calls
        `middleware_chain.register_plugin_callback(plugin_id, callback)`
        where callback closes over the plugin's ControlPlaneServer's
        middleware-invoke send mechanism.
      - On plugin MIDDLEWARE_REGISTER message arrival (path-a wiring):
        control_plane.py calls `middleware_chain.register_middleware(
        plugin_id, middleware_id, priority, capability_filters)`.
      - On plugin transition out of healthy: supervisor calls
        `middleware_chain.unregister_middleware(plugin_id)` (no
        middleware_id = remove all for plugin) +
        `middleware_chain.unregister_plugin_callback(plugin_id)`.

    Daemon-side dispatch:
      - Aggregator (F.2 argus/plugin/aggregator.py) calls
        `await middleware_chain.invoke_chain(prefixed_tool_name,
        request_ctx)` BEFORE its own dispatch. Returns the final
        request_ctx (if no short-circuit; aggregator then forwards) OR a
        short-circuit response (aggregator returns immediately).
    """

    def __init__(
        self,
        *,
        default_timeout_s: float = DEFAULT_MIDDLEWARE_TIMEOUT_S,
    ) -> None:
        # (plugin_id, middleware_id) → _MiddlewareEntry
        self._registry: dict[tuple[str, str], _MiddlewareEntry] = {}
        # plugin_id → invoke callback (bound by path-a wiring at
        # plugin-healthy transition); absent until registered
        self._plugin_callbacks: dict[str, PluginInvokeCallback] = {}
        # Monotonic registration counter; assigns _MiddlewareEntry.
        # registration_order at register_middleware time
        self._next_registration_order: int = 0
        # Per-middleware INVOKE timeout (sealed default 2s)
        self._default_timeout_s: float = default_timeout_s

    # === MiddlewareChain Protocol implementation ===

    def register_middleware(
        self,
        plugin_id: str,
        middleware_id: str,
        priority: int,
        capability_filters: list[str],
    ) -> None:
        """Register a middleware position. Idempotent on (plugin_id,
        middleware_id) — repeat calls REPLACE the entry (covers plugin
        re-registering with updated priority or filters after a re-spawn).

        Validates `priority` is in [0, 100] (matches manifest schema
        Lifecycle.priority Field(ge=0, le=100)). On out-of-range: WARN log
        + clamp to nearest valid (priority < 0 → 0; priority > 100 → 100)
        for robustness."""
        if priority < 0:
            _log.warning(
                "middleware_chain: plugin %r middleware %r priority %d < 0; clamping to 0",
                plugin_id,
                middleware_id,
                priority,
            )
            priority = 0
        elif priority > 100:
            _log.warning(
                "middleware_chain: plugin %r middleware %r priority %d > 100; clamping to 100",
                plugin_id,
                middleware_id,
                priority,
            )
            priority = 100

        key = (plugin_id, middleware_id)
        entry = _MiddlewareEntry(
            plugin_id=plugin_id,
            middleware_id=middleware_id,
            priority=priority,
            capability_filters=tuple(capability_filters),
            registration_order=self._next_registration_order,
        )
        self._next_registration_order += 1
        self._registry[key] = entry
        _log.info(
            "middleware_chain: registered plugin=%r middleware=%r priority=%d filters=%r order=%d",
            plugin_id,
            middleware_id,
            priority,
            capability_filters,
            entry.registration_order,
        )

    def unregister_middleware(
        self,
        plugin_id: str,
        middleware_id: str | None = None,
    ) -> None:
        """Remove middleware. If `middleware_id` is None, removes ALL
        middleware for plugin (typically called on plugin transition out
        of healthy). Idempotent on missing registrations."""
        if middleware_id is None:
            removed = [k for k in self._registry if k[0] == plugin_id]
            for k in removed:
                del self._registry[k]
            _log.info(
                "middleware_chain: unregistered ALL middleware for plugin %r (%d removed)",
                plugin_id,
                len(removed),
            )
        else:
            self._registry.pop((plugin_id, middleware_id), None)
            _log.info(
                "middleware_chain: unregistered plugin=%r middleware=%r",
                plugin_id,
                middleware_id,
            )

    async def invoke_chain(
        self,
        prefixed_tool_name: str,
        request_ctx: dict[str, Any],
    ) -> dict[str, Any]:
        """Walk the chain for a tool dispatch. Returns the final response
        envelope (short-circuit OR final request_ctx after all matching
        middleware have run).

        Sequence:
          1. Build the ordered list of matching middleware (filter by
             capability_filters glob match; sort by priority asc +
             registration_order asc).
          2. For each matching middleware in order:
             a. If no plugin callback registered (race during healthy
                transition): DEBUG-log + SKIP (request_ctx passed through).
             b. Invoke via callback with self._default_timeout_s.
             c. On asyncio.TimeoutError: WARN-log + SKIP (request_ctx
                passed through).
             d. On callback exception: WARN-log + SKIP.
             e. On reply with `result` populated AND `error=None`:
                SHORT-CIRCUIT — return the result envelope immediately.
             f. On reply with `error` populated: WARN-log the error +
                SKIP this position (request_ctx passed through; do NOT
                short-circuit on error; treat as a no-op middleware).
             g. On reply with empty/None result: no mutation; current_ctx
                unchanged; continue chain.
          3. Return `{"result": current_ctx}` after all matching middleware
             have run without short-circuit.
        """
        ordered = self._matching_middleware_in_order(prefixed_tool_name)
        current_ctx: dict[str, Any] = request_ctx
        for entry in ordered:
            callback = self._plugin_callbacks.get(entry.plugin_id)
            if callback is None:
                _log.debug(
                    "middleware_chain: plugin %r has no callback; skipping middleware %r",
                    entry.plugin_id,
                    entry.middleware_id,
                )
                continue

            try:
                reply = await callback(
                    entry.plugin_id,
                    entry.middleware_id,
                    current_ctx,
                    self._default_timeout_s,
                )
            except asyncio.TimeoutError:
                _log.warning(
                    "middleware_chain: plugin %r middleware %r timed out after %.1fs; skipping",
                    entry.plugin_id,
                    entry.middleware_id,
                    self._default_timeout_s,
                )
                continue
            except Exception as exc:
                _log.warning(
                    "middleware_chain: plugin %r middleware %r invocation raised %s; skipping",
                    entry.plugin_id,
                    entry.middleware_id,
                    exc,
                )
                continue

            error = reply.get("error")
            result = reply.get("result")

            if error is not None:
                _log.warning(
                    "middleware_chain: plugin %r middleware %r returned error %r;"
                    " skipping (chain continues)",
                    entry.plugin_id,
                    entry.middleware_id,
                    error,
                )
                continue

            if result is not None and result:
                # Short-circuit: middleware returned a complete response
                _log.info(
                    "middleware_chain: short-circuit by plugin %r middleware %r",
                    entry.plugin_id,
                    entry.middleware_id,
                )
                return result  # type: ignore[return-value]

            # Empty/None result: treat as observation (no mutation); continue.

        # All matching middleware ran without short-circuit; return final
        # envelope. Caller (aggregator) takes this as the post-chain
        # request_ctx and proceeds to dispatch.
        return {"result": current_ctx}

    # === Concrete-only callback registration ===
    # Path-a follow-up wiring calls these on plugin healthy/unhealthy
    # transitions. Not in F.1 Protocol — same pattern as F.3.events.

    def register_plugin_callback(
        self, plugin_id: str, callback: PluginInvokeCallback
    ) -> None:
        """Bind a per-plugin async middleware-invoke callback. Called by
        path-a wiring on plugin healthy transition. Idempotent — REPLACES
        any existing callback."""
        self._plugin_callbacks[plugin_id] = callback
        _log.info("middleware_chain: registered callback for plugin %r", plugin_id)

    def unregister_plugin_callback(self, plugin_id: str) -> None:
        """Remove the per-plugin callback. Idempotent on missing plugin_id.
        Does NOT remove middleware registrations — caller should also
        unregister_middleware(plugin_id) for full cleanup."""
        self._plugin_callbacks.pop(plugin_id, None)
        _log.info("middleware_chain: unregistered callback for plugin %r", plugin_id)

    # === Internal helpers ===

    def _matching_middleware_in_order(
        self, prefixed_tool_name: str
    ) -> list[_MiddlewareEntry]:
        """Filter registry by capability_filters glob match against
        prefixed_tool_name; sort by (priority asc, registration_order asc).
        Returns the ordered list of entries the chain walks for this
        dispatch."""
        matching: list[_MiddlewareEntry] = []
        for entry in self._registry.values():
            if not entry.capability_filters:
                # Empty filters = match all
                matching.append(entry)
                continue
            if any(
                fnmatch.fnmatchcase(prefixed_tool_name, pattern)
                for pattern in entry.capability_filters
            ):
                matching.append(entry)
        # Sort by priority asc, registration_order asc (stable)
        matching.sort(key=lambda e: (e.priority, e.registration_order))
        return matching

    # === Query helpers (NOT in F.1 Protocol; for introspection/debug) ===

    def list_chain_for_tool(
        self, prefixed_tool_name: str
    ) -> list[tuple[str, str, int]]:
        """Return the ordered list of (plugin_id, middleware_id, priority)
        tuples that would be invoked for prefixed_tool_name. For
        introspection / status endpoints."""
        return [
            (e.plugin_id, e.middleware_id, e.priority)
            for e in self._matching_middleware_in_order(prefixed_tool_name)
        ]

    def list_middleware_for_plugin(
        self, plugin_id: str
    ) -> list[tuple[str, int, list[str]]]:
        """Return the list of (middleware_id, priority, capability_filters)
        tuples registered for plugin_id. For introspection."""
        return [
            (e.middleware_id, e.priority, list(e.capability_filters))
            for e in self._registry.values()
            if e.plugin_id == plugin_id
        ]


# ============================================================================
# Factory — create_middleware_chain
# ============================================================================


def create_middleware_chain(
    *,
    default_timeout_s: float = DEFAULT_MIDDLEWARE_TIMEOUT_S,
) -> MiddlewareChainImpl:
    """Construct a MiddlewareChainImpl. No constructor args beyond
    default_timeout_s (sealed v1 = 2.0s). Plugin callbacks + middleware
    registrations land post-construction via path-a follow-up wiring.

    The daemon's startup (path-a follow-up commit) creates a single
    MiddlewareChainImpl instance via this factory and passes it to:
      - The supervisor's lifecycle hooks (register/unregister_plugin_
        callback on healthy/unhealthy; unregister_middleware(plugin_id)
        for full plugin-out cleanup).
      - The control_plane.py MiddlewareRegisterMessage handler (currently
        stubbed at lines 289-300; path-a rewires to call
        chain.register_middleware(plugin_id, msg.middleware_id,
        msg.priority, msg.capability_filters)).
      - The aggregator (F.2 argus/plugin/aggregator.py) — daemon-side
        wiring may interpose chain.invoke_chain() BEFORE
        aggregator.dispatch_tool_call() so plugin middleware can intercept
        ALL prefixed tool dispatches. (Implementation choice in path-a
        wiring; not this worker's scope.)
    """
    return MiddlewareChainImpl(default_timeout_s=default_timeout_s)
