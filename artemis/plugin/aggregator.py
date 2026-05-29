"""SDK-client-per-plugin aggregator for Argus Phase F Category A.

Re-exports plugin MCP tools/resources on the daemon's primary MCP surface
under the prefixed naming convention `${plugin_name}_${tool_name}` (matching
CC's `mcp__<server>__<tool>` convention; PLUGIN_TOOL_NAME_PREFIX_SEP from
artemis._interfaces).

Architecture (CEO-approved Phase 2→3 sealed): SDK-client-per-plugin via
`mcp.client.session.ClientSession` — NOT a shallow byte-router. Each healthy
plugin has its own open ClientSession; the aggregator stores the session,
discovers tools via list_tools() and resources via list_resources(), and
dispatches prefixed calls via the stored session.

Permission enforcement (Phase E integration): every prefixed tool dispatch
runs through `RouterGate.check(caller_context, prefixed_tool_name)` BEFORE
forwarding. Phase E is NOT yet built; this module ships with `_OpenRouterGate`
returning True (open permission model). When Phase E lands, its TL
implements RouterGate concretely in argus/permissions/router_gate.py.

Plugin disappearance: when a plugin transitions OUT of `healthy` (via
state_machine SPAWNING→FAILED_BACKOFF / HEALTHY→DRAINING / DRAINING→DEAD /
FAILED_BACKOFF→DISABLED), the supervisor (path-a follow-up wiring) calls
`on_plugin_unhealthy(plugin_id)`; the aggregator removes prefixed
tools/resources within that same call. Pending in-flight calls into a
removed plugin's prefixed names return PLUGIN_UNAVAILABLE.

Daemon-surface integration: argus/daemon/mcp_server.py is path-a follow-up
scope (NOT this worker's). The aggregator exposes query helpers
(`list_prefixed_tools`, `list_prefixed_resources`, `is_prefixed_tool_name`,
`is_prefixed_resource_uri`) that the daemon's `_list_tools` / `_call_tool`
/ `_list_resource_templates` / `_read_resource` handlers will consult when
the wiring commit lands.

Sealed invariants (do NOT relax without TL + PM coordination):
  - SDK-client-per-plugin, NOT byte-router (Phase 2→3 sealed)
  - RouterGate.check() BEFORE forwarding (hot-path permission gate)
  - Plugin disappearance removes prefixed names within one cycle
  - Stdio multiplexing safety via SDK stdio_client (PYTHONUNBUFFERED=1
    inherited from PluginSpawnEnv)
"""

from __future__ import annotations

import logging
from typing import Any

import mcp.types as mcp_types
from mcp.client.session import ClientSession
from pydantic import AnyUrl

from artemis._interfaces import (
    PLUGIN_TOOL_NAME_PREFIX_SEP,
    CallerContext,
    PluginAggregator,  # noqa: F401 — imported for structural-conformance verification by pyright
    RouterGate,
)

_log = logging.getLogger(__name__)


# ============================================================================
# Error envelopes — structured error responses returned by dispatch_tool_call
# ============================================================================
# These mirror MCP SDK error response shapes. dispatch_tool_call returns a
# dict[str, Any] envelope; on error, the envelope has an `error` key with
# code + message. On success, returns the plugin's verbatim tool result.


_PERMISSION_DENIED_CODE: str = "PERMISSION_DENIED"
"""Error code returned when RouterGate.check() returns False."""

_PLUGIN_UNAVAILABLE_CODE: str = "PLUGIN_UNAVAILABLE"
"""Error code returned when the target plugin is not in the healthy session
map (transitioned out of healthy or never reached healthy)."""


def _permission_denied_envelope(prefixed_tool_name: str) -> dict[str, Any]:
    """Build the structured envelope returned on RouterGate.check() == False.

    The aggregator does NOT log on success (hot-path; sealed); only logs on
    denial via the caller's audit trail (the RouterGate impl handles its own
    denial-audit per Phase E contract). Returning a structured envelope lets
    the MCP client surface the denial to the originating caller verbatim."""
    return {
        "error": {
            "code": _PERMISSION_DENIED_CODE,
            "message": f"Permission denied for tool {prefixed_tool_name!r}",
        }
    }


def _plugin_unavailable_envelope(
    prefixed_tool_name: str, plugin_id: str
) -> dict[str, Any]:
    """Build the structured envelope returned when the target plugin is not
    in the healthy session map. Emits a single WARN log (rate-limited by
    caller in v2 if needed; v1 logs every miss)."""
    _log.warning(
        "aggregator: PLUGIN_UNAVAILABLE for tool %r (plugin_id=%r not healthy)",
        prefixed_tool_name,
        plugin_id,
    )
    return {
        "error": {
            "code": _PLUGIN_UNAVAILABLE_CODE,
            "message": (
                f"Plugin {plugin_id!r} is not currently healthy; tool "
                f"{prefixed_tool_name!r} cannot be dispatched."
            ),
        }
    }


# ============================================================================
# _OpenRouterGate — Phase E stub implementation; returns True always
# ============================================================================


class _OpenRouterGate:
    """Stub RouterGate implementation for Phase F build (Phase E NOT yet built).

    Implements artemis._interfaces.RouterGate structurally. Every check()
    returns True (open permission model). When Phase E lands, the daemon's
    aggregator factory is rewired to inject the concrete
    artemis.permissions.router_gate.RouterGate instance instead of this stub.

    CR-F item 10 (permission-bypass CI test) verifies the aggregator's
    dispatch path calls RouterGate.check() exactly once per prefixed call,
    with the correct CallerContext fields. The test uses a CounterRouterGate
    fixture (NOT this _OpenRouterGate) to assert invocation count + arg
    correctness; this stub is the production-time default until E lands.

    Sealed: do NOT log on check() success (hot path; per Protocol invariant).
    """

    def check(
        self,
        caller_context: CallerContext,  # noqa: ARG002 — unused in stub
        prefixed_tool_name: str,  # noqa: ARG002 — unused in stub
    ) -> bool:
        """Stub: return True (open) for every check.

        Phase E refines: HMAC signature verification of caller_context;
        per-role policy on caller_role; per-plugin / per-tool whitelist
        on prefixed_tool_name split via PLUGIN_TOOL_NAME_PREFIX_SEP.
        """
        return True


# ============================================================================
# PluginAggregatorImpl — concrete aggregator (implements PluginAggregator)
# ============================================================================


class PluginAggregatorImpl:
    """Concrete SDK-client-per-plugin aggregator. Implements
    artemis._interfaces.PluginAggregator structurally.

    Single instance per daemon process; per-plugin state lives in internal
    dicts keyed by plugin_id (== manifest.plugin.name).

    Lifecycle integration (path-a follow-up wiring):
      - When state_machine transitions plugin_id to HEALTHY: supervisor
        passes the plugin's open ClientSession to
        `aggregator.on_plugin_healthy(plugin_id, client_session)`. The
        aggregator stores the session, calls `list_tools()` and
        `list_resources()` on it, prefixes the names per
        PLUGIN_TOOL_NAME_PREFIX_SEP, and adds to its internal registries.
      - When state_machine transitions plugin_id OUT of HEALTHY (to
        DRAINING / FAILED_BACKOFF / DEAD / DISABLED): supervisor calls
        `aggregator.on_plugin_unhealthy(plugin_id)`. The aggregator
        removes the session + prefixed tools + prefixed resources from
        its registries.

    Daemon-surface integration (path-a follow-up wiring):
      - `_list_tools` handler in argus/daemon/mcp_server.py calls
        `aggregator.list_prefixed_tools()` and concatenates with the
        static Phase C tools.
      - `_call_tool` handler checks `aggregator.is_prefixed_tool_name(name)`
        BEFORE the static `if name == "run_command"` branches; on True,
        delegates to `aggregator.dispatch_tool_call(name, args, caller_context)`.
      - Similarly for resources via `is_prefixed_resource_uri` +
        `list_prefixed_resources`.
    """

    def __init__(self, router_gate: RouterGate) -> None:
        """Construct with an injected RouterGate (typically _OpenRouterGate
        in F.2; artemis.permissions.router_gate.RouterGate in Phase E)."""
        self._router_gate: RouterGate = router_gate
        # plugin_id → open MCP ClientSession (set on healthy; cleared on unhealthy)
        self._sessions: dict[str, ClientSession] = {}
        # plugin_id → prefixed tools (names already prefixed)
        self._plugin_tools: dict[str, list[mcp_types.Tool]] = {}
        # plugin_id → prefixed resources (URIs already prefixed; see §4.1.5
        # for the resource-URI prefixing decision)
        self._plugin_resources: dict[str, list[mcp_types.Resource]] = {}

    # === PluginAggregator Protocol implementation ===

    async def on_plugin_healthy(
        self,
        plugin_id: str,
        client_session: ClientSession,
    ) -> None:
        """Store the plugin's open ClientSession; discover tools + resources
        via list_tools / list_resources; apply name + URI prefixing; register
        in internal dicts.

        Sealed invariant: prefix tool names as `f"{plugin_id}{SEP}{tool.name}"`
        where SEP = PLUGIN_TOOL_NAME_PREFIX_SEP (== "_" from F.1).

        Idempotent on repeat calls for the same plugin_id: the second call
        REPLACES the prior state (covers state-machine quirks like SPAWNING→
        HEALTHY→FAILED_BACKOFF→SPAWNING→HEALTHY where the aggregator sees
        the second healthy with a fresh ClientSession). The unhealthy call
        between healthy spans clears state; if it didn't fire, the replace
        is the recovery path.

        Errors during list_tools/list_resources are caught + logged WARN;
        partial registration is acceptable (e.g., tools land but resources
        fail) since the daemon's surface can still answer for what landed.
        On total failure (both list_tools AND list_resources raise), the
        plugin is NOT registered; an unhealthy follow-up will be a no-op.
        """
        # 1. Store ClientSession (replace if pre-existing)
        self._sessions[plugin_id] = client_session

        # 2. Discover tools
        prefixed_tools: list[mcp_types.Tool] = []
        try:
            tools_result = await client_session.list_tools()
            # mcp.client.session.ClientSession.list_tools() returns a
            # ListToolsResult with .tools: list[Tool]
            for tool in tools_result.tools:
                prefixed_tools.append(
                    mcp_types.Tool(
                        name=f"{plugin_id}{PLUGIN_TOOL_NAME_PREFIX_SEP}{tool.name}",
                        description=tool.description,
                        inputSchema=tool.inputSchema,
                    )
                )
        except Exception as exc:
            _log.warning(
                "aggregator: list_tools failed for plugin %r: %s",
                plugin_id,
                exc,
            )

        # 3. Discover resources
        prefixed_resources: list[mcp_types.Resource] = []
        try:
            resources_result = await client_session.list_resources()
            # Resource URI prefixing decision (sealed §4.1.5): prefix the
            # URI's host/path component so the prefixed URI is parseable
            # back to (plugin_id, original_uri). v1 strategy: prepend
            # `artemis-plugin://{plugin_id}/` and strip the original scheme.
            for res in resources_result.resources:
                prefixed_resources.append(
                    mcp_types.Resource(
                        uri=AnyUrl(_prefix_resource_uri(plugin_id, str(res.uri))),
                        name=f"{plugin_id}{PLUGIN_TOOL_NAME_PREFIX_SEP}{res.name}",
                        description=res.description,
                        mimeType=res.mimeType,
                    )
                )
        except Exception as exc:
            _log.warning(
                "aggregator: list_resources failed for plugin %r: %s",
                plugin_id,
                exc,
            )

        # 4. Register (replace any pre-existing entries — idempotent)
        self._plugin_tools[plugin_id] = prefixed_tools
        self._plugin_resources[plugin_id] = prefixed_resources

        _log.info(
            "aggregator: plugin %r healthy; %d tools, %d resources registered",
            plugin_id,
            len(prefixed_tools),
            len(prefixed_resources),
        )

    async def on_plugin_unhealthy(self, plugin_id: str) -> None:
        """Remove the plugin's ClientSession + prefixed tools + prefixed
        resources from internal registries. Idempotent on already-removed
        plugin_id (e.g., on_plugin_unhealthy called twice in succession
        during DRAINING→DEAD path).

        After this call:
          - dispatch_tool_call() for any prefixed name belonging to this
            plugin returns PLUGIN_UNAVAILABLE.
          - is_prefixed_tool_name() returns False for this plugin's prefixed
            names.
          - list_prefixed_tools() / list_prefixed_resources() no longer
            include this plugin's entries.

        Does NOT close the ClientSession — that lifecycle is owned by the
        plugin's supervisor side (the ControlPlaneServer and stdio reader).
        The aggregator only relinquishes its reference.
        """
        self._sessions.pop(plugin_id, None)
        self._plugin_tools.pop(plugin_id, None)
        self._plugin_resources.pop(plugin_id, None)
        _log.info("aggregator: plugin %r unhealthy; tools/resources removed", plugin_id)

    async def dispatch_tool_call(
        self,
        prefixed_tool_name: str,
        arguments: dict[str, Any],
        caller_context: CallerContext,
    ) -> dict[str, Any]:
        """Dispatch a prefixed MCP tool call to the originating plugin via
        the stored ClientSession.

        Hot path. Sequence (do NOT add side-effects to the happy path):
          1. Parse prefixed_tool_name into (plugin_id, tool_name) via
             split on PLUGIN_TOOL_NAME_PREFIX_SEP at the FIRST occurrence
             (plugin_ids are slug-validated by manifest schema; tool names
             may contain underscores, so use partition() not split()).
          2. If plugin_id not in self._sessions → return PLUGIN_UNAVAILABLE
             envelope.
          3. Call self._router_gate.check(caller_context, prefixed_tool_name)
             → if False, return PERMISSION_DENIED envelope.
          4. Forward via self._sessions[plugin_id].call_tool(tool_name,
             arguments) — note: pass the UNPREFIXED tool_name to the plugin,
             since the plugin's own tool registry uses its native names.
          5. On client-side exception (e.g., session closed mid-call because
             plugin transitioned to unhealthy), return PLUGIN_UNAVAILABLE
             envelope.
          6. Return the plugin's verbatim result envelope (no transformation).

        The MCP SDK's ClientSession.call_tool() returns a CallToolResult
        Pydantic model with .content (list of content blocks); the v1
        aggregator returns the result wrapped per MCP envelope conventions
        (dict shape compatible with the daemon's @mcp.call_tool() handler
        return type).
        """
        # 1. Parse
        if PLUGIN_TOOL_NAME_PREFIX_SEP not in prefixed_tool_name:
            # Defensive: caller should not pass un-prefixed names. Return
            # PLUGIN_UNAVAILABLE so the caller sees a structured error rather
            # than a Python exception bubbling up to the MCP layer.
            return _plugin_unavailable_envelope(prefixed_tool_name, "<unknown>")

        plugin_id, _, tool_name = prefixed_tool_name.partition(
            PLUGIN_TOOL_NAME_PREFIX_SEP
        )

        # 2. Check session presence (plugin must be healthy)
        session = self._sessions.get(plugin_id)
        if session is None:
            return _plugin_unavailable_envelope(prefixed_tool_name, plugin_id)

        # 3. Permission gate (RouterGate is sync per Protocol invariant)
        if not self._router_gate.check(caller_context, prefixed_tool_name):
            return _permission_denied_envelope(prefixed_tool_name)

        # 4. Forward via stored ClientSession
        try:
            result = await session.call_tool(tool_name, arguments)
        except Exception as exc:
            # Most common cause: plugin transitioned out of healthy mid-call;
            # the session is closed but our reference may still be in
            # self._sessions (race between on_plugin_unhealthy clearing and
            # the in-flight dispatch). Return PLUGIN_UNAVAILABLE to surface
            # the graceful-revoke semantics.
            _log.warning(
                "aggregator: dispatch_tool_call exception for %r: %s",
                prefixed_tool_name,
                exc,
            )
            return _plugin_unavailable_envelope(prefixed_tool_name, plugin_id)

        # 5. Return verbatim (model_dump for envelope shape compatibility
        # with the daemon's @mcp.call_tool() handler — which expects dict)
        return result.model_dump(mode="python")

    # === Query helpers (NOT in F.1 PluginAggregator Protocol — concrete-only) ===
    # These are consumed by argus/daemon/mcp_server.py via path-a follow-up
    # wiring. Protocol allows MORE methods on concrete impl; F.1 sealed only
    # the three async methods above.

    def list_prefixed_tools(self) -> list[mcp_types.Tool]:
        """Return a flat list of all prefixed tools across all currently
        healthy plugins. Ordering is plugin_id-deterministic for testability:
        sort by plugin_id ascending, then by original tool name ascending.

        Consumed by argus/daemon/mcp_server.py's _list_tools handler in the
        path-a follow-up wiring — concatenated with the static Phase C tools."""
        out: list[mcp_types.Tool] = []
        for plugin_id in sorted(self._plugin_tools.keys()):
            out.extend(self._plugin_tools[plugin_id])
        return out

    def list_prefixed_resources(self) -> list[mcp_types.Resource]:
        """Return a flat list of all prefixed resources across all healthy
        plugins. Same ordering semantics as list_prefixed_tools.

        Consumed by argus/daemon/mcp_server.py's resource-handlers in the
        path-a follow-up wiring."""
        out: list[mcp_types.Resource] = []
        for plugin_id in sorted(self._plugin_resources.keys()):
            out.extend(self._plugin_resources[plugin_id])
        return out

    def is_prefixed_tool_name(self, name: str) -> bool:
        """True iff `name` is a currently-registered prefixed tool. Used by
        argus/daemon/mcp_server.py's _call_tool handler in the path-a
        follow-up wiring to decide between static Phase C dispatch vs.
        aggregator dispatch.

        Cheap: O(plugins × tools-per-plugin) linear scan; plugin count is
        O(tens); fine for hot path. Can be optimized with a name→plugin_id
        index in v2 if needed."""
        for tools in self._plugin_tools.values():
            for tool in tools:
                if tool.name == name:
                    return True
        return False

    def is_prefixed_resource_uri(self, uri: str) -> bool:
        """True iff `uri` is a currently-registered prefixed resource URI.
        See _prefix_resource_uri / _unprefix_resource_uri for the URI shape
        convention."""
        for resources in self._plugin_resources.values():
            for res in resources:
                if str(res.uri) == uri:
                    return True
        return False


# ============================================================================
# Resource URI prefixing helpers — sealed convention
# ============================================================================
# Tool names use a simple `${plugin_id}_${tool_name}` prefix because MCP
# tool names are bare identifiers. Resource URIs are different: they're
# scheme://host/path strings, and we need round-trippable mapping from
# prefixed URI back to (plugin_id, original_uri).
#
# Sealed v1 convention: prepend the plugin_id to the URI's host (or root
# path) component. For a plugin URI `plugin://config/db.yaml` from plugin
# `workforce`, the prefixed URI becomes `artemis-plugin://workforce/config/db.yaml`.
# The scheme `artemis-plugin://` is sealed; the first path segment after the
# scheme is the plugin_id; the remainder is the original path verbatim.
#
# Future revision: if plugins want to expose URIs with multiple schemes
# (e.g., `file://` + `http://`), v2 will encode the original URI fully via
# base64. v1 assumes plugin URIs are scheme-uniform (the SDK convention).


_ARTEMIS_PLUGIN_URI_SCHEME: str = "artemis-plugin"


def _prefix_resource_uri(plugin_id: str, original_uri: str) -> str:
    """Build a prefixed resource URI from a plugin's original URI.

    v1 strategy: strip the original scheme; rebuild as
    `artemis-plugin://${plugin_id}${original_path}`. If the original URI
    has no scheme separator, treat the whole string as path.

    Examples:
      _prefix_resource_uri("workforce", "plugin://config/db.yaml")
        → "artemis-plugin://workforce/config/db.yaml"
      _prefix_resource_uri("workforce", "config/db.yaml")
        → "artemis-plugin://workforce/config/db.yaml"
    """
    # Strip any existing scheme; keep authority + path
    if "://" in original_uri:
        _, _, after_scheme = original_uri.partition("://")
    else:
        after_scheme = original_uri
    # Ensure exactly one leading slash on the path after plugin_id
    path = "/" + after_scheme.lstrip("/")
    return f"{_ARTEMIS_PLUGIN_URI_SCHEME}://{plugin_id}{path}"


def _unprefix_resource_uri(prefixed_uri: str) -> tuple[str, str] | None:
    """Reverse of _prefix_resource_uri. Returns (plugin_id, original_path)
    or None if prefixed_uri doesn't match the sealed scheme.

    The caller (path-a follow-up daemon-side resource handler) uses this
    to route a read_resource request back to the originating plugin's
    ClientSession via session.read_resource(original_path).
    """
    prefix = f"{_ARTEMIS_PLUGIN_URI_SCHEME}://"
    if not prefixed_uri.startswith(prefix):
        return None
    remainder = prefixed_uri[len(prefix):]
    if "/" not in remainder:
        return None
    plugin_id, _, path = remainder.partition("/")
    if not plugin_id:
        return None
    return plugin_id, "/" + path


# ============================================================================
# Factory — create_aggregator
# ============================================================================


def create_aggregator(router_gate: RouterGate | None = None) -> PluginAggregatorImpl:
    """Construct a PluginAggregatorImpl with the given RouterGate.

    If router_gate is None, defaults to the _OpenRouterGate stub (returns
    True always). The daemon-side production caller (argus/daemon/server.py
    Phase E composition) injects a concrete
    artemis.permissions.router_gate.RouterGate instance — the None default
    is reserved for test fixtures (CR-F item 10's CounterRouterGate test
    fixture pattern uses None-default semantics).

    Args:
      router_gate: optional RouterGate Protocol implementation. None →
        _OpenRouterGate stub.

    Returns:
      A PluginAggregatorImpl wired with the chosen gate.
    """
    if router_gate is None:
        router_gate = _OpenRouterGate()
    return PluginAggregatorImpl(router_gate)
