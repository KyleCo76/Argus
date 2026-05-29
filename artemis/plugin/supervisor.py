"""Plugin supervisor for Argus Phase A.a2 (Surface D).

Wiring layer that turns the protocol foundation (manifest schema + control-plane
RPC + state machine) into a working plugin platform.

Design decisions:
  - plugin_id == manifest.plugin.name (slug; unique within plugins_dir); the
    state machine distinguishes plugin_id from plugin_name but they are equal
    in this implementation since manifest names are globally unique slugs.
  - _spawn_one uses a ``restart: bool`` flag to distinguish two spawn paths:
      * Initial path (restart=False): current state is DISCOVERED / DEAD /
        DISABLED; _spawn_one drives DISCOVERED→PENDING (step 5) then
        PENDING→SPAWNING (step 7).
      * Restart path (restart=True): _restart_after_backoff already drove
        FAILED_BACKOFF→SPAWNING before calling _spawn_one; steps 5 and 7
        are skipped to avoid duplicate / illegal transitions.
  - shutdown_all and stop_plugin do NOT explicitly call transition(DEAD);
    the on_exit callback handles DRAINING→DEAD via state_machine.on_exit,
    keeping the DRAINING-path logic in one place.
  - Verification harness (inline python -c) uses Option B _StubProcessSupervisor
    (asyncio.create_subprocess_exec) rather than coupling to a1's concrete
    thread-init semantics. Production wiring uses a1's concrete ProcessSupervisor
    verified via pyright structural Protocol conformance.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import pathlib
import sys
from collections.abc import Callable, Coroutine
from typing import Any

from artemis._interfaces import (
    ARTEMIS_CONTROL_SOCK_ENV,
    ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE,
    Database,
    EventBus,
    ExitInfo,
    HookContributionAggregator,
    HookContributionEntry,
    HookSemantic,
    MiddlewareChain,
    PluginAggregator,
    ProcessHandle,
    ProcessSupervisor,
)
from artemis.plugin.argus_internal_signals import emit_internal_signal
from artemis.plugin.control_plane import ControlPlaneServer, LifecycleHandler
from artemis.plugin.manifest import PluginManifest, load_manifest
from artemis.plugin.state_machine import PluginState, StateMachine

log = logging.getLogger(__name__)

# External daemon names that may appear in plugin `dependencies.required` declarations
# but are NOT Argus plugins; the supervisor skips these in topo_sort instead of raising.
_EXTERNAL_DAEMON_DEPS: frozenset[str] = frozenset({"hermes"})


class _LifecycleChainHandler:
    """Wraps state_machine.on_register to also fire Phase F lifecycle callbacks.

    Path-a-wiring artifact: bridges Phase A.a2 sealed state_machine to Phase F
    surfaces without modifying state_machine.py (sealed).

    Composition order on on_register (SPAWNING→HEALTHY trigger):
      1. state_machine.on_register (Phase A invariant; MUST complete first)
      2. event_bus.register_plugin_callback + middleware_chain.register_plugin_callback
      3. aggregator.on_plugin_healthy(plugin_id, client_session=None)
      4. hook_aggregator.on_plugin_healthy(plugin_id, manifest_details)
    """

    def __init__(
        self,
        state_machine: StateMachine,
        *,
        get_control_plane_server: Callable[[str], "ControlPlaneServer | None"],
        get_manifest_hook_contributions: Callable[
            [str], "dict[HookSemantic, list[HookContributionEntry]] | None"
        ],
        aggregator: "PluginAggregator | None",
        event_bus: "EventBus | None",
        middleware_chain: "MiddlewareChain | None",
        hook_aggregator: "HookContributionAggregator | None",
    ) -> None:
        self._state_machine = state_machine
        self._get_control_plane_server = get_control_plane_server
        self._get_manifest_hook_contributions = get_manifest_hook_contributions
        self._aggregator = aggregator
        self._event_bus = event_bus
        self._middleware_chain = middleware_chain
        self._hook_aggregator = hook_aggregator

    async def on_register(self, plugin_name: str, pid: int, started_at: float) -> None:
        await self._state_machine.on_register(plugin_name, pid, started_at)
        await self._fire_phase_f_on_healthy(plugin_name)

    async def _fire_phase_f_on_healthy(self, plugin_id: str) -> None:
        cps = self._get_control_plane_server(plugin_id)

        if self._event_bus is not None and cps is not None:
            async def _event_cb(_pid: str, topic: str, data: dict[str, Any]) -> None:
                await cps.broadcast_event(topic, data)
            self._event_bus.register_plugin_callback(plugin_id, _event_cb)  # type: ignore[attr-defined]

        if self._middleware_chain is not None and cps is not None:
            async def _mw_cb(
                _pid: str, mid: str, ctx: dict[str, Any], timeout: float
            ) -> dict[str, Any]:
                return await cps.send_middleware_invoke(mid, ctx, timeout_seconds=timeout)
            self._middleware_chain.register_plugin_callback(plugin_id, _mw_cb)  # type: ignore[attr-defined]

        if self._aggregator is not None:
            await self._aggregator.on_plugin_healthy(plugin_id, None)  # type: ignore[arg-type]

        if self._hook_aggregator is not None:
            details = self._get_manifest_hook_contributions(plugin_id)
            if details:
                await self._hook_aggregator.on_plugin_healthy(plugin_id, details)


class PluginSupervisor:
    """Orchestrates plugin discovery, dependency-ordered spawn, control-plane
    wiring, on_exit reaping with restart-after-backoff, and graceful drain.

    Sealed invariants:
      - One PluginSupervisor per daemon process (manages all plugins)
      - One ControlPlaneServer per plugin (bound at the per-plugin UDS)
      - One shared StateMachine instance (state_machine implements LifecycleHandler
        for every ControlPlaneServer)
      - All a1.ProcessSupervisor.spawn calls flow through this class
      - Per-plugin /run/artemis/plugins/<name>/ created before spawn
    """

    def __init__(
        self,
        process_supervisor: ProcessSupervisor,
        state_machine: StateMachine,
        db: Database,
        *,
        plugins_dir: str | os.PathLike[str] = "/etc/artemis/plugins.d",
        sock_path_template: str = ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE,
        # Phase F path-a wiring (None means not wired; lifecycle callbacks no-op).
        aggregator: PluginAggregator | None = None,
        event_bus: EventBus | None = None,
        middleware_chain: MiddlewareChain | None = None,
        hook_aggregator: HookContributionAggregator | None = None,
    ) -> None:
        self._process_supervisor = process_supervisor
        self._state_machine = state_machine
        self._db = db
        self._plugins_dir = pathlib.Path(plugins_dir)
        self._sock_path_template = sock_path_template
        # Keyed by plugin_id (== manifest.plugin.name)
        self._manifests: dict[str, PluginManifest] = {}
        self._plugin_servers: dict[str, tuple[ControlPlaneServer, ProcessHandle]] = {}
        # Phase F surfaces (None = not wired)
        self._aggregator = aggregator
        self._event_bus = event_bus
        self._middleware_chain = middleware_chain
        self._hook_aggregator = hook_aggregator
        # Build lifecycle handler — Phase F surfaces wired or passthrough
        if any(s is not None for s in (aggregator, event_bus, middleware_chain, hook_aggregator)):
            _handler: LifecycleHandler = _LifecycleChainHandler(
                state_machine=state_machine,
                get_control_plane_server=self._get_control_plane_server,
                get_manifest_hook_contributions=self._get_manifest_hook_contributions,
                aggregator=aggregator,
                event_bus=event_bus,
                middleware_chain=middleware_chain,
                hook_aggregator=hook_aggregator,
            )
        else:
            _handler = state_machine
        self._lifecycle_handler: LifecycleHandler = _handler

    # =========================================================================
    # Public lifecycle
    # =========================================================================

    async def discover_and_start_all(self) -> None:
        """Scan plugins_dir for artemis-plugin.toml files; load + validate via
        Surface A; topo-sort the dependency graph; spawn in order. Raises
        on cyclic deps, unknown deps, duplicate plugin names, or invalid manifests.
        """
        manifests: dict[str, PluginManifest] = {}
        for toml_path in self._plugins_dir.rglob("artemis-plugin.toml"):
            manifest = load_manifest(toml_path)
            plugin_id = manifest.plugin.name
            if plugin_id in manifests:
                raise ValueError(
                    f"Duplicate plugin name {plugin_id!r}: found at {toml_path}"
                    f" and at least one other location in {self._plugins_dir}"
                )
            manifests[plugin_id] = manifest

        if not manifests:
            log.info("plugin_supervisor: no plugins found in %s", self._plugins_dir)
            return

        # Register all with state machine → DISCOVERED state (idempotent)
        for plugin_id, manifest in manifests.items():
            await self._state_machine.register_plugin(
                plugin_id,
                manifest.plugin.name,
                manifest.lifecycle.spawning_timeout_seconds,
            )

        self._manifests.update(manifests)

        # Spawn in dependency-ordered sequence
        ordered = self._topo_sort(manifests)
        for plugin_id in ordered:
            await self.start_plugin(plugin_id)

    async def shutdown_all(self, *, grace_seconds: float = 10.0) -> None:
        """Graceful drain: for each HEALTHY plugin, send DRAIN; await
        DrainResponse within grace_seconds; kill the sub-process. Idempotent.

        The DRAINING→DEAD transition is handled by each plugin's on_exit callback
        (state_machine.on_exit sees DRAINING → transitions DEAD). This avoids a
        race where the plugin exits between send_drain() and an explicit
        transition() call here.
        """
        for plugin_id, (server, handle) in list(self._plugin_servers.items()):
            try:
                state = self._state_machine.get_state(plugin_id)
            except KeyError:
                continue
            if state != PluginState.HEALTHY:
                continue

            await self._state_machine.transition(
                plugin_id, PluginState.DRAINING, reason="daemon shutdown"
            )
            try:
                await server.send_drain(
                    grace_seconds=grace_seconds, reason="daemon shutdown"
                )
            except Exception as exc:
                log.warning(
                    "plugin_supervisor: drain failed for %r: %s; proceeding to kill",
                    plugin_id,
                    exc,
                )

            # Kill ensures the OS process is gone; on_exit handles DRAINING→DEAD
            await self._process_supervisor.kill(
                handle, signal=15, grace_seconds=grace_seconds
            )

    # =========================================================================
    # Per-plugin ops (also consumed by Surface E artemis-ctl)
    # =========================================================================

    async def start_plugin(self, plugin_id: str) -> None:
        """Spawn a single plugin (already-discovered; in DISCOVERED or DEAD or
        DISABLED state). Drives state through PENDING→SPAWNING via _spawn_one;
        spawning_timeout task awaits REGISTER → HEALTHY or timeout → FAILED_BACKOFF.
        """
        manifest = self._manifests[plugin_id]
        await self._spawn_one(plugin_id, manifest, restart=False)

    async def stop_plugin(self, plugin_id: str, *, grace_seconds: float = 5.0) -> None:
        """Drain + stop a single plugin (HEALTHY → DRAINING → DEAD via on_exit)."""
        if plugin_id not in self._plugin_servers:
            return
        server, handle = self._plugin_servers[plugin_id]

        try:
            state = self._state_machine.get_state(plugin_id)
        except KeyError:
            return
        if state != PluginState.HEALTHY:
            return

        await self._state_machine.transition(
            plugin_id, PluginState.DRAINING, reason="stop_plugin"
        )
        try:
            await server.send_drain(grace_seconds=grace_seconds, reason="stop_plugin")
        except Exception as exc:
            log.warning(
                "plugin_supervisor: drain failed for %r during stop: %s",
                plugin_id,
                exc,
            )

        await self._process_supervisor.kill(
            handle, signal=15, grace_seconds=grace_seconds
        )

    async def restart_plugin(self, plugin_id: str, *, grace_seconds: float = 5.0) -> None:
        """stop_plugin → start_plugin. Used by artemis-ctl upgrade-plugin /
        rollback-plugin (Surface E).
        """
        await self.stop_plugin(plugin_id, grace_seconds=grace_seconds)
        # After stop_plugin, state is DEAD (via on_exit DRAINING→DEAD).
        # start_plugin → _spawn_one drives DEAD→PENDING→SPAWNING.
        await self.start_plugin(plugin_id)

    # =========================================================================
    # Queries
    # =========================================================================

    def get_state(self, plugin_id: str) -> PluginState:
        """Pass-through to state_machine.get_state."""
        return self._state_machine.get_state(plugin_id)

    def list_plugins(self) -> list[tuple[str, str, PluginState]]:
        """Pass-through to state_machine.all_plugins."""
        return self._state_machine.all_plugins()

    # =========================================================================
    # Private helpers
    # =========================================================================

    def _get_control_plane_server(self, plugin_id: str) -> "ControlPlaneServer | None":
        """Lookup helper for the lifecycle chain handler."""
        pair = self._plugin_servers.get(plugin_id)
        return pair[0] if pair is not None else None

    def _get_manifest_hook_contributions(
        self, plugin_id: str
    ) -> "dict[HookSemantic, list[HookContributionEntry]] | None":
        """Extract HookContributionsCapability.details for plugin's manifest."""
        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            return None
        for cap in manifest.capabilities:
            if cap.type == "hook_contributions":
                return cap.details  # type: ignore[return-value]
        return None

    async def _spawn_one(
        self,
        plugin_id: str,
        manifest: PluginManifest,
        *,
        restart: bool = False,
    ) -> None:
        """Per-plugin spawn sequence.

        restart=False (initial path): drives DISCOVERED/DEAD/DISABLED→PENDING
        (step 5) then PENDING→SPAWNING (step 7).

        restart=True (_restart_after_backoff path): FAILED_BACKOFF→SPAWNING was
        already driven by the caller; steps 5 and 7 are skipped.
        """
        # 1-4. Compute socket path first (shared by makedirs, server, and env)
        sock_path = self._sock_path_template.format(plugin_name=manifest.plugin.name)

        # 1. Ensure per-plugin run directory exists. Derived from sock_path_template
        #    so that a custom template (e.g. /tmp/artemis-verify/... in tests) creates
        #    the right directory rather than the production /run/artemis/plugins/... path.
        #    ControlPlaneServer.start() also calls makedirs on the same dir;
        #    os.makedirs exist_ok=True makes both calls harmlessly idempotent.
        os.makedirs(os.path.dirname(sock_path), exist_ok=True)

        # 2-3. Create ControlPlaneServer and bind UDS
        server = ControlPlaneServer(
            manifest.plugin.name,
            lifecycle_handler=self._lifecycle_handler,
            sock_path_template=self._sock_path_template,
            event_bus=self._event_bus,
            middleware_chain=self._middleware_chain,
        )
        await server.start()

        # 4. Build env: base env + plugin overrides; sealed entries win on collision.
        # Prepend the daemon's Python bin directory to PATH so plugin subprocesses can
        # resolve "python" (from manifest entrypoint) via the same interpreter regardless
        # of whether the daemon was launched from an activated venv or by absolute path.
        _python_bin = str(pathlib.Path(sys.executable).parent)
        _base_path = os.environ.get("PATH", "")
        env: dict[str, str] = {
            **os.environ,
            **manifest.plugin.env,
            ARTEMIS_CONTROL_SOCK_ENV: sock_path,
            "PYTHONUNBUFFERED": "1",
            "PATH": (
                _python_bin + os.pathsep + _base_path
                if _python_bin not in _base_path.split(os.pathsep)
                else _base_path
            ),
        }

        # 5 + 7. Drive state to SPAWNING BEFORE yielding to spawn.
        # CRITICAL ordering: asyncio.create_subprocess_exec (or any async spawn)
        # yields the event loop, during which the ControlPlaneServer's dispatch
        # loop may process an incoming REGISTER message. on_register fires
        # SPAWNING→HEALTHY, which is only valid if state is already SPAWNING.
        # Doing PENDING→SPAWNING AFTER spawn would leave state in PENDING when
        # the plugin sends REGISTER, causing an illegal PENDING→HEALTHY transition
        # that on_register's error handler swallows — REGISTER is silently dropped.
        if not restart:
            await self._state_machine.transition(
                plugin_id, PluginState.PENDING, reason="spawn started"
            )
            await self._state_machine.transition(
                plugin_id, PluginState.SPAWNING, reason="sub-process forking"
            )

        # 6. Fork + exec via a1.ProcessSupervisor (yields event loop)
        on_exit = self._make_on_exit(plugin_id, server)
        handle = await self._process_supervisor.spawn(
            name=manifest.plugin.name,
            argv=manifest.plugin.entrypoint,
            env=env,
            on_exit=on_exit,
        )

        # 8. Track server + handle (replace any stale entry from a previous run)
        self._plugin_servers[plugin_id] = (server, handle)

        # 9. Schedule spawning timeout as a background task
        asyncio.create_task(
            self._spawning_timeout(
                plugin_id,
                server,
                handle,
                manifest.lifecycle.spawning_timeout_seconds,
            ),
            name=f"spawning-timeout-{plugin_id}",
        )

    def _make_on_exit(
        self,
        plugin_id: str,
        server: ControlPlaneServer,
    ) -> Callable[[ExitInfo], Coroutine[Any, Any, None]]:
        """Return an async callback closed over plugin_id + server.

        Invoked by a1.ProcessSupervisor's reaper thread (via
        asyncio.run_coroutine_threadsafe) when the child process exits.
        """

        async def _on_exit(exit_info: ExitInfo) -> None:
            # 1. Let state_machine decide the next state (DRAINING→DEAD or
            #    HEALTHY/SPAWNING→FAILED_BACKOFF; stale states are no-ops)
            await self._state_machine.on_exit(plugin_id, exit_info)

            # 2. Phase F lifecycle cleanup (each no-op if surface is None)
            if self._aggregator is not None:
                await self._aggregator.on_plugin_unhealthy(plugin_id)
            # II.6 internal signal emission (additive — alongside on_plugin_unhealthy callback).
            try:
                await emit_internal_signal(
                    signal_name="plugin_unhealthy",
                    target="pm-argus",
                    payload=json.dumps(
                        {"plugin_id": plugin_id, "trigger": "on_exit_callback"},
                        sort_keys=True,
                    ),
                    urgency="normal",
                )
            except Exception:
                log.exception(
                    "emit_internal_signal failed for plugin_unhealthy plugin_id=%s; continuing",
                    plugin_id,
                )
            if self._event_bus is not None:
                self._event_bus.unsubscribe(plugin_id)
                self._event_bus.unregister_plugin_callback(plugin_id)  # type: ignore[attr-defined]
            if self._middleware_chain is not None:
                self._middleware_chain.unregister_middleware(plugin_id)
                self._middleware_chain.unregister_plugin_callback(plugin_id)  # type: ignore[attr-defined]
            if self._hook_aggregator is not None:
                await self._hook_aggregator.on_plugin_unhealthy(plugin_id)

            # 3. Close the UDS (server for this run is done regardless)
            await server.stop()

            # 4. Remove from tracking so _plugin_servers is consistent
            self._plugin_servers.pop(plugin_id, None)

            # 5. Schedule restart if state_machine says we should
            should_restart, delay = self._state_machine.restart_eligible(plugin_id)
            if should_restart and delay is not None:
                asyncio.create_task(
                    self._restart_after_backoff(plugin_id, delay),
                    name=f"restart-backoff-{plugin_id}",
                )

        return _on_exit

    async def _spawning_timeout(
        self,
        plugin_id: str,
        server: ControlPlaneServer,
        handle: ProcessHandle,
        timeout_seconds: int,
    ) -> None:
        """Sleep timeout_seconds; if still SPAWNING, kill the process.

        The kill triggers the normal waitpid→on_exit path, which drives
        SPAWNING→FAILED_BACKOFF and schedules restart-after-backoff.
        """
        await asyncio.sleep(timeout_seconds)

        try:
            state = self._state_machine.get_state(plugin_id)
        except KeyError:
            return  # Plugin was removed; stale task

        if state == PluginState.HEALTHY:
            return  # REGISTER arrived in time; nothing to do

        if state == PluginState.SPAWNING:
            log.warning(
                "plugin_supervisor: spawning timeout for %r after %ds; killing",
                plugin_id,
                timeout_seconds,
            )
            # Kill signals the process; on_exit fires via waitpid and handles
            # SPAWNING→FAILED_BACKOFF + restart scheduling
            await self._process_supervisor.kill(handle, signal=15, grace_seconds=5.0)

        # Any other state (DEAD, DISABLED, etc.): stale task; no-op

    async def _restart_after_backoff(
        self, plugin_id: str, delay_seconds: float
    ) -> None:
        """Sleep delay_seconds; drive FAILED_BACKOFF→SPAWNING; re-spawn.

        Uses restart=True on _spawn_one so the FAILED_BACKOFF→SPAWNING
        transition (done here) is not repeated inside _spawn_one.
        """
        log.info(
            "plugin_supervisor: restart backoff for %r: %.1fs delay",
            plugin_id,
            delay_seconds,
        )
        await asyncio.sleep(delay_seconds)

        # Guard: plugin might have been manually stopped or disabled during backoff
        try:
            state = self._state_machine.get_state(plugin_id)
        except KeyError:
            return

        if state != PluginState.FAILED_BACKOFF:
            log.debug(
                "plugin_supervisor: backoff woke for %r but state is %r; aborting restart",
                plugin_id,
                state.value,
            )
            return

        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            log.error(
                "plugin_supervisor: no manifest for %r; cannot restart after backoff",
                plugin_id,
            )
            return

        # Drive FAILED_BACKOFF → SPAWNING (restart path; _spawn_one will skip
        # the PENDING→SPAWNING pair since restart=True)
        await self._state_machine.transition(
            plugin_id,
            PluginState.SPAWNING,
            reason="restart-after-backoff",
        )

        await self._spawn_one(plugin_id, manifest, restart=True)

    def _topo_sort(self, manifests: dict[str, PluginManifest]) -> list[str]:
        """Kahn's algorithm topological sort over the hard-deps DAG.

        Returns plugin_ids in start order. Within each Kahn level (set of plugins
        with no remaining unsatisfied hard deps), the ordering is:
          1. lifecycle.priority DESC (higher priority starts first)
          2. soft-deps-satisfied DESC (more optional deps already in started set
             → start earlier; tiebreaks between equal-priority plugins)
          3. plugin.name ASC (deterministic lexicographic final tiebreak)

        Raises ValueError on cyclic hard dep or unknown dep reference.
        """
        # Build reverse adjacency: for each dep, which plugins depend on it?
        in_degree: dict[str, int] = {pid: 0 for pid in manifests}
        dependents: dict[str, list[str]] = {pid: [] for pid in manifests}

        for pid, manifest in manifests.items():
            for dep_name in manifest.lifecycle.dependencies.required:
                if dep_name in _EXTERNAL_DAEMON_DEPS:
                    log.warning(
                        "plugin %s declared external-daemon dep %s; skipping in topo_sort",
                        pid,
                        dep_name,
                    )
                    continue
                if dep_name not in manifests:
                    raise ValueError(
                        f"Plugin {pid!r} requires unknown plugin {dep_name!r}"
                        f" (not found in {self._plugins_dir})"
                    )
                in_degree[pid] += 1
                dependents[dep_name].append(pid)

        # Kahn: start with all zero-in-degree nodes
        queue: list[str] = [pid for pid, d in in_degree.items() if d == 0]
        result: list[str] = []
        started: set[str] = set()

        while queue:
            # Sort the current Kahn level by the priority chain defined above
            queue.sort(
                key=lambda pid: (
                    -manifests[pid].lifecycle.priority,
                    -sum(
                        1
                        for dep in manifests[pid].lifecycle.dependencies.optional
                        if dep in started
                    ),
                    manifests[pid].plugin.name,
                )
            )
            pid = queue.pop(0)
            result.append(pid)
            started.add(pid)

            for dep_pid in dependents[pid]:
                in_degree[dep_pid] -= 1
                if in_degree[dep_pid] == 0:
                    queue.append(dep_pid)

        if len(result) != len(manifests):
            raise ValueError(
                "Cyclic hard dependency detected in plugin dependency graph"
            )

        return result
