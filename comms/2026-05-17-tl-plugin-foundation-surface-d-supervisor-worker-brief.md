# Worker Brief — Surface D: Plugin Supervisor (a2 / Phase A.a2)

**Author:** tl-plugin-foundation
**Date:** 2026-05-17
**Status:** DRAFT for PM-Argus review-before-launch-script-author (per interim Argus doctrine)
**Worker identity:** `supervisor-worker` (per PM convention)
**Spawn:** Option α (Hermes `spawn_agent` + PM-Argus-authored launch script with `--model sonnet`)
**Parent:** tl-plugin-foundation
**Wall-clock estimate:** ~3-4 worker-days (largest a2 scope yet; ~600-800 LOC across 2 files + minimal stub plugin)

---

## Surface D in context

Surface D is the WIRING + ORCHESTRATION LAYER that turns a2's protocol foundation (manifest schema + control-plane RPC + state machine) into a working plugin platform. It:
- Discovers plugins by reading argus-plugin.toml files from a configurable directory
- Topologically sorts the dependency graph (hard-deps block; soft-deps yield to `lifecycle.priority` tiebreaks); rejects cyclic deps
- Spawns each plugin's sub-process via `a1.ProcessSupervisor` (Linux-only; pdeathsig=SIGKILL; dedicated supervisor thread)
- Wires the per-plugin control-plane `ControlPlaneServer` to the shared `StateMachine` (state_machine implements LifecycleHandler structurally — Surface C's worker confirmed this works)
- Coordinates restart-after-backoff (consumes state_machine's `restart_eligible()` decision; schedules asyncio sleep + re-spawn)
- Orchestrates graceful drain on daemon shutdown
- Ships a minimal reference stub plugin (argus/_reference_stub.py) used by Surface D's inline subprocess verification harness to satisfy CR-A items 9 + 10 FULL

**Not in this worker's scope:**
- The aggregator (Phase F's Plugin-Extensions sub-TL)
- Phase B's hook injection (separate TL)
- Phase D's session lifecycle commands (separate TL)
- argus-ctl admin CLI (Surface E's worker; consumes my supervisor's `upgrade_plugin` / `rollback_plugin` methods if any)
- Plugin permission enforcement (Phase E's TL-Permissions)
- The actual systemd Type=notify wiring (a1's W4 worker)

**Hard constraints for this worker (sealed; do not deviate):**
- All wiring is via the Protocols + classes already encoded in `argus._interfaces`, `argus.plugin.manifest`, `argus.plugin.control_plane`, `argus.plugin.state_machine`. NO new Protocols. NO field additions to existing models. If something seems missing, ESCALATE — don't invent.
- Plugin permission enforcement is OUT OF SCOPE — supervisor reads manifest.permissions.required_relationship but does NOT enforce it (Phase E's domain). Just persist + pass-through.
- The aggregator pattern (SDK-client-per-plugin via `mcp.client.session.ClientSession`) is NOT built here — Phase F's domain. Supervisor focuses on the lifecycle wiring foundation.

---

## 1. Identity + scope

| | |
|---|---|
| **Agent ID** | `supervisor-worker` |
| **Role** | sonnet implementation WORKER |
| **Parent** | `tl-plugin-foundation` |
| **Hermes target for STATUS_REPORTs** | `tl-plugin-foundation` |
| **Working directory** | per PM-Argus convention (likely `/tmp/supervisor-worker/`) |
| **Spawn mechanism** | Option α |

---

## 2. DOCTRINE BLOCK (verbatim — DO NOT paraphrase)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer. PM-Argus's worker launch script passes `--model sonnet` to claude;
you spawn directly on sonnet from turn 1 — no action required from you.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Plugin-Foundation).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Plugin-Foundation;
sub-task boundaries are TL-defined. Mid-flight escalation on non-trivial
findings (scope-drift, unexpected pyright/ruff errors, interface
incompatibility) is REQUIRED — do not silently push past.
```

**Additional doctrine:**
- LSP-vs-CLI provenance: only escalate on CLI tool failures. `.venv/bin/ruff` and `.venv/bin/pyright` (or `~/.local/bin/` if .venv is incomplete — Surfaces B/C found them there) are the authoritative checks.
- Hermes message_type: `STATUS_REPORT` (child→parent; validator-accepted).
- L0 send-keys after every Hermes send to tl-plugin-foundation.

---

## 3. Bootstrap order

Reads required (in order):

1. **This brief in full** (you're reading it).
2. **Plan §Phase-A `<mandatory>` block + the a2 paragraph (sealed):** `docs/plans/designs/argus-plan.md` lines 142–199. Specifically note: dependency graph topological sort with cyclic-dep detection (hard deps block; soft deps yield to `lifecycle.priority` tiebreaks); restart-with-exponential-backoff is `state_machine`'s domain (Surface C owns); stdio multiplexing safety (drain stderr — a1's supervisor responsibility; `PYTHONUNBUFFERED=1` set in env).
3. **The sealed interface contracts:** `argus/_interfaces.py` — read in FULL. Specifically:
   - `ProcessSupervisor` Protocol (a1) — async `spawn(name, argv, *, env, cwd, on_exit) → ProcessHandle` + async `kill(handle, *, signal, grace_seconds) → None`; on_exit typed `Callable[[ExitInfo], Coroutine[Any, Any, None]]` NOT Awaitable
   - `ProcessHandle` + `ExitInfo` (frozen dataclasses)
   - `Database` Protocol — `execute()` only matters for supervisor's optional audit-row writes (state_machine handles its own)
   - `ARGUS_CONTROL_SOCK_PATH_TEMPLATE` (path template you `.format(plugin_name=...)`)
   - `PluginSpawnEnv` TypedDict (sealed env entries you must always include)
   - `SPAWNING_TIMEOUT_*_SECONDS` (informational; manifest enforces bounds)
4. **The completed Surface A manifest schema:** `argus/plugin/manifest.py` (167 LOC). Read in full. You will `from argus.plugin.manifest import load_manifest, PluginManifest, PluginInfo, Lifecycle, Dependencies, Permissions, Capability`. Discover via `load_manifest(path)` for each argus-plugin.toml found.
5. **The completed Surface B control plane:** `argus/plugin/control_plane.py` + `argus/plugin/control_plane_messages.py`. Read in full. You will `from argus.plugin.control_plane import ControlPlaneServer, LifecycleHandler` — instantiate one ControlPlaneServer per plugin; inject the shared StateMachine as the LifecycleHandler (StateMachine implements the Protocol structurally; pyright accepts).
6. **The completed Surface C state machine:** `argus/plugin/state_machine.py` (347 LOC). Read in full. You will `from argus.plugin.state_machine import StateMachine, PluginState`. Instantiate ONE StateMachine per daemon process; call `register_plugin()` + `transition()` + `on_exit()` + `restart_eligible()` per the lifecycle below.
7. **Conductor Review A items 9 + 10 (your acceptance gate — FULL completion of both):** `docs/plans/designs/argus-plan.md` lines 219–220 — "Control-plane ZMQ-over-UDS RPC round-trips REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN for a stub plugin" (item 9 FULL — full subprocess round-trip with real spawned stub plugin) + "Plugin lifecycle state machine transitions discovered → pending → spawning → healthy on the stub plugin; exponential-backoff restart kicks in when stub plugin crashes; disabled state reached after `max_restart_per_minute=5`" (item 10 FULL — subprocess crash-and-restart with actual ProcessSupervisor + on_exit reaping).

**Forbidden reads:** other plan phase sections (B–H); the design doc; Phase F materials; Phase E (TL-Permissions) materials. Source of truth is plan §Phase-A + this brief + _interfaces.py + Surface A/B/C files.

---

## 4. Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing the bootstrap order:

```
mcp__hermes__send_message(
    target='tl-plugin-foundation',
    message_type='STATUS_REPORT',
    payload='Bootstrap complete: brief absorbed; Surface A/B/C/a1 dependencies identified; ARGUS_CONTROL_SOCK_PATH_TEMPLATE + on_exit Coroutine signature understood; CR-A items 9 + 10 FULL verification approach (subprocess via reference stub plugin) clear; beginning implementation.'
)
```

Plus L0 send-keys notify.

---

## 5. Scope — files to author

### 5.1 `argus/plugin/supervisor.py` — primary deliverable (~500-650 LOC)

**Class structure:**

```python
class PluginSupervisor:
    """Orchestrates plugin discovery, dependency-ordered spawn, control-plane
    wiring, on_exit reaping with restart-after-backoff, and graceful drain.
    
    Sealed invariants:
      - One PluginSupervisor per daemon process (manages all plugins)
      - One ControlPlaneServer per plugin (bound at the per-plugin UDS)
      - One shared StateMachine instance (state_machine implements LifecycleHandler
        for every ControlPlaneServer)
      - All a1.ProcessSupervisor.spawn calls flow through this class
      - Per-plugin /run/argus/plugins/<name>/ created before spawn
    """
    
    def __init__(
        self,
        process_supervisor: ProcessSupervisor,  # a1's; injected
        state_machine: StateMachine,            # Surface C's; injected
        db: Database,                           # a1's; injected (passed through to state_machine + may write supervisor-level audit)
        *,
        plugins_dir: str | os.PathLike[str] = "/etc/argus/plugins.d",
        sock_path_template: str = ARGUS_CONTROL_SOCK_PATH_TEMPLATE,
    ) -> None: ...
    
    # === Public lifecycle ===
    
    async def discover_and_start_all(self) -> None:
        """Scan plugins_dir for argus-plugin.toml files; load + validate via
        Surface A; topo-sort the dependency graph; spawn in order. Raises
        on cyclic deps or invalid manifest."""
    
    async def shutdown_all(self, *, grace_seconds: float = 10.0) -> None:
        """Graceful drain: for each HEALTHY plugin, send DRAIN; await
        DrainResponse within grace_seconds; transition to DEAD; kill the
        sub-process. Idempotent."""
    
    # === Per-plugin ops (also consumed by Surface E argus-ctl) ===
    
    async def start_plugin(self, plugin_id: str) -> None:
        """Spawn a single plugin (already-discovered; in DISCOVERED or DEAD
        or DISABLED state). Goes through DISCOVERED→PENDING→SPAWNING via
        state_machine; awaits REGISTER → HEALTHY or spawning_timeout →
        FAILED_BACKOFF."""
    
    async def stop_plugin(self, plugin_id: str, *, grace_seconds: float = 5.0) -> None:
        """Drain + stop a single plugin (HEALTHY → DRAINING → DEAD)."""
    
    async def restart_plugin(self, plugin_id: str, *, grace_seconds: float = 5.0) -> None:
        """stop_plugin → start_plugin. Used by argus-ctl upgrade-plugin /
        rollback-plugin (Surface E)."""
    
    # === Queries ===
    
    def get_state(self, plugin_id: str) -> PluginState:
        """Pass-through to state_machine.get_state."""
    
    def list_plugins(self) -> list[tuple[str, str, PluginState]]:
        """Pass-through to state_machine.all_plugins."""
```

**Private helpers (sealed structure; implement per these specs):**

```python
async def _spawn_one(self, plugin_id: str, manifest: PluginManifest) -> None:
    """Per-plugin spawn sequence:
    1. mkdir -p /run/argus/plugins/<plugin_name>/  (use os.makedirs exist_ok=True)
    2. Create ControlPlaneServer(plugin_name, lifecycle_handler=self._state_machine,
                                 sock_path_template=self._sock_path_template)
    3. await server.start()  (binds UDS)
    4. Build env = {**os.environ, **manifest.plugin.env, ARGUS_CONTROL_SOCK: <path>,
                    PYTHONUNBUFFERED: '1'}
       (sealed entries WIN on collision; PluginSpawnEnv TypedDict shape)
    5. await state_machine.transition(plugin_id, PENDING, reason="spawn started")
    6. handle = await process_supervisor.spawn(
                    name=manifest.plugin.name,
                    argv=manifest.plugin.entrypoint,
                    env=env,
                    on_exit=self._make_on_exit(plugin_id, server, handle_ref))
    7. await state_machine.transition(plugin_id, SPAWNING, reason="sub-process forked")
    8. asyncio.create_task(self._spawning_timeout(plugin_id, server, handle,
                                                   manifest.lifecycle.spawning_timeout_seconds))
    
    Track in self._plugin_servers: dict[plugin_id, (server, handle)]
    """

def _make_on_exit(self, plugin_id, server, handle_ref) -> Callable:
    """Returns an async callback closed over plugin_id + server. When
    invoked (a1.ProcessSupervisor's reaper thread schedules it on the loop):
    1. await state_machine.on_exit(plugin_id, exit_info)
    2. await server.stop()  (close socket; we'll create a new one on restart)
    3. self._plugin_servers.pop(plugin_id, None)
    4. should_restart, delay = state_machine.restart_eligible(plugin_id)
    5. if should_restart: asyncio.create_task(
            self._restart_after_backoff(plugin_id, delay))
    """

async def _spawning_timeout(self, plugin_id, server, handle, timeout_seconds) -> None:
    """asyncio.sleep(timeout_seconds); check state_machine.get_state(plugin_id):
       - if HEALTHY: REGISTER arrived; no-op
       - if SPAWNING: timeout; await process_supervisor.kill(handle);
         state_machine.on_exit will fire eventually with kill signal; that
         path transitions SPAWNING→FAILED_BACKOFF + schedules restart-backoff
       - Other state: stale; no-op
    """

async def _restart_after_backoff(self, plugin_id, delay_seconds) -> None:
    """asyncio.sleep(delay_seconds); look up manifest by plugin_id; call
    state_machine.transition(FAILED_BACKOFF → SPAWNING) (handled inside
    _spawn_one via PENDING→SPAWNING); call _spawn_one(plugin_id, manifest).
    
    Wait — the transition sequence is FAILED_BACKOFF → SPAWNING directly
    (per Surface C's _VALID_TRANSITIONS); NOT through PENDING. Use:
       await state_machine.transition(plugin_id, PluginState.SPAWNING, reason="restart-after-backoff")
       Then _spawn_one's internal SPAWNING transition is REDUNDANT for the
       restart path.
    
    Refactor: _spawn_one accepts a `from_state` parameter to know whether
    to do the PENDING→SPAWNING or FAILED_BACKOFF→SPAWNING transition;
    OR split into _spawn_initial vs _spawn_restart. Worker's choice;
    DOCUMENT the decision in the file's module docstring.
    """

def _topo_sort(self, manifests: dict[str, PluginManifest]) -> list[str]:
    """Standard Kahn's algorithm topological sort over the hard-deps DAG.
    Returns plugin_ids in start order. Within each "level" (no remaining
    hard deps), sort by manifest.lifecycle.priority DESCENDING (higher
    priority starts first); ties broken by plugin_name lexicographic.
    
    Soft-deps (Dependencies.optional) are NOT used for the hard ordering;
    they're best-effort signals used only for tiebreaking when priorities
    are equal: a plugin with more soft-deps already in the "started" set
    starts earlier than one with fewer.
    
    Raises ValueError on cyclic hard-dep (cycle detected by Kahn when
    not all nodes are emittable).
    """
```

**Dependency rules (sealed):**

- **Hard deps (manifest.lifecycle.dependencies.required):** BLOCK startup. Plugin X with `required=["Y"]` cannot start until Y is HEALTHY. Cyclic → ValueError at topo sort time.
- **Soft deps (manifest.lifecycle.dependencies.optional):** ADVISORY. Plugin X with `optional=["Y"]` prefers Y started before X but doesn't block. Topo sort uses them for tiebreaking only.
- **Priority (manifest.lifecycle.priority):** Integer 0–100. Higher = starts earlier within a Kahn level.
- **Tiebreak chain:** priority DESC → soft-deps-satisfied DESC → plugin_name ASC.

### 5.2 `argus/_reference_stub.py` — minimal stub plugin (~80-120 LOC; required for CR-A items 9+10 FULL verification)

Single-file module runnable via `python -m argus._reference_stub`. Implements the plugin side of the control-plane handshake:

```python
"""Reference stub plugin for Argus Phase A.a2 verification.

NOT a production plugin — only used by Surface D's subprocess verification
harness to satisfy CR-A items 9 + 10 FULL. Phase F plugins implement the
same handshake via the (future) plugin-developer SDK.
"""

# Behavior:
# 1. Read ARGUS_CONTROL_SOCK env (mandatory; exit 1 if absent)
# 2. Connect to the UDS via zmq.asyncio DEALER socket
# 3. Send REGISTER with this process's pid + plugin_name (from sys.argv? or env?
#    use a STUB_PLUGIN_NAME env-var the verification harness sets;
#    fallback to socket-path-derived name for ad-hoc invocation)
# 4. Loop forever:
#    - Receive messages
#    - If HEALTH_CHECK: respond with HealthCheckResponse (correlation_id echoed)
#    - If DRAIN: respond with DrainResponse, exit_after_response timer for SHUTDOWN
#    - If SHUTDOWN: respond with ShutdownResponse, then sys.exit(0)
#    - If anything else: log + ignore
# 5. On SIGTERM (graceful shutdown signal from supervisor.kill): exit 143 (128+15)
#    so on_exit ExitInfo.signal == 15
```

Use Surface B's `control_plane_messages` Pydantic models for serialization. Import them: `from argus.plugin.control_plane_messages import ...`.

### 5.3 Inline subprocess verification harness (NOT a separate file; single `python -c` invocation)

This is the heaviest verification artifact yet — actually spawns a subprocess via `a1.ProcessSupervisor.spawn`. It needs a real a1.ProcessSupervisor instance.

**Two options for the harness ProcessSupervisor:**
- **Option A (cleaner):** Use a1's concrete `argus.daemon.supervisor.ProcessSupervisor` directly. Requires it to be importable + Linux. If a1's supervisor needs daemon-thread setup that can't be done casually in a verification harness, escalate.
- **Option B (fallback):** Implement a tiny in-harness `_StubProcessSupervisor` that satisfies the Protocol via `subprocess.Popen` + asyncio. Easier to control; doesn't depend on a1's exact thread/init semantics.

**Recommend Option B for verification simplicity.** A 50-LOC stub that satisfies ProcessSupervisor Protocol is cleaner than coupling to a1's full implementation for a verification artifact. Production wiring will use a1's concrete; verification proves the wiring is correct via Protocol conformance.

**Verification flow (single `python -c "..."` heredoc):**

```python
# Setup: temp dir with one argus-plugin.toml pointing at argus._reference_stub
# Override sock_path_template to "/tmp/argus-verify/{plugin_name}/control.sock"
# (Surface B's worker found /run/argus/ not writable in verification context;
#  using /tmp matches their precedent)

# Instantiate StateMachine, _StubProcessSupervisor, _StubDB
# Instantiate PluginSupervisor with all injections

# Test 1: discover_and_start_all → REGISTER lands → state goes to HEALTHY
# Test 2: send_health_check via server → HealthCheckResponse received
# Test 3: shutdown_all → DRAIN → DrainResponse → DEAD
# Test 4 (separate stub): start_plugin → crash (kill subprocess SIGTERM) →
#         FAILED_BACKOFF → restart-after-backoff → SPAWNING → HEALTHY
# Test 5: 6 rapid crashes within 60s → DISABLED reached

# Print PASS for each test; structured assertions on state transitions
```

**Note on the stub-vs-real ProcessSupervisor decision:** if you choose Option B (stub), note this clearly in the completion STATUS_REPORT. Production wiring with a1's concrete is verified through pyright structural conformance at type-check time.

### 5.4 No new pyproject.toml deps

Supervisor consumes: stdlib (os, asyncio, signal, time, collections, contextlib) + a1 Protocols + Surface A/B/C classes + pyzmq (already in pyproject.toml from Surface B). NO new deps. Reference stub uses pyzmq (already there).

---

## 6. Mid-flight checkpoint STATUS_REPORTs

Event-driven on escalation + ONE planned mid-flight:

**Planned checkpoint:** "topo sort + _spawn_one + on_exit wiring complete; beginning verification harness" — useful TL orchestration signal.

**Escalation-driven triggers (per §9):**
- a1.ProcessSupervisor concrete needed for Option A verification but importable-from-daemon-thread is awkward (resolve via Option B stub)
- Surface A/B/C Protocol/class shape mismatches (escalate; do NOT modify other a2 files)
- Any temptation to add fields to PluginManifest / ControlPlaneServer / StateMachine
- Topo sort cyclic-dep detection logic causing confusion (escalate)
- /run/argus/ permission issues in verification harness (use /tmp/argus-verify/ per Surface B precedent)

---

## 7. Pre-CI verification — CLI tools only

```bash
ruff check argus/  # or .venv/bin/ruff or ~/.local/bin/ruff per env discovery
pyright argus/
git add argus/plugin/supervisor.py argus/_reference_stub.py
git diff --cached --stat
```

Acceptable: ruff clean; pyright 0 errors / 0 warnings / 0 informations. Strategy 1: NO pytest. Inline subprocess verification via single `python -c` invocation.

---

## 8. Completion STATUS_REPORT format

```
== Deliverables ==
- argus/plugin/supervisor.py (X lines, PluginSupervisor + topo sort + _spawn_one + on_exit wiring + drain orchestration)
- argus/_reference_stub.py (X lines, stub plugin for verification)
- pyproject.toml: unchanged

== Verification (CLI tools only) ==
- ruff check argus/ → PASS
- pyright argus/ → PASS
- git diff --cached --stat → <verbatim>
- Inline subprocess verification harness: PASS
  - Test 1: discover_and_start_all → REGISTER → HEALTHY ✓
  - Test 2: send_health_check → HealthCheckResponse ✓
  - Test 3: shutdown_all → DRAIN → DEAD ✓
  - Test 4: crash via SIGTERM → FAILED_BACKOFF → restart-after-backoff → HEALTHY ✓
  - Test 5: 6 rapid crashes → DISABLED ✓

== Design-points coverage ==
- topo sort: Kahn's algorithm; cyclic-dep ValueError ✓
- Hard-deps block; soft-deps tiebreak; priority DESC tiebreak ✓
- _spawn_one: mkdir /run/argus/plugins/<n>/ → ControlPlaneServer.start → build env → ProcessSupervisor.spawn → state_machine transitions ✓
- _make_on_exit: state_machine.on_exit → restart_eligible → asyncio.create_task(_restart_after_backoff) ✓
- _spawning_timeout: asyncio.sleep + check state → kill if still SPAWNING ✓
- _restart_after_backoff: sleep → transition FAILED_BACKOFF→SPAWNING → re-spawn ✓
- shutdown_all: per HEALTHY plugin → DRAIN → DrainResponse → DEAD ✓
- StateMachine injected as LifecycleHandler for each ControlPlaneServer ✓
- Reference stub: REGISTER on connect; respond to HEALTH_CHECK/DRAIN/SHUTDOWN ✓

== Stage state ==
[git status --short]

== Notes / surprises ==
- Verification harness used Option [A/B] ProcessSupervisor — [rationale]
- [any other non-routine observations]
```

---

## 9. Escalation conditions

1. **a1.ProcessSupervisor concrete not usable in verification harness** → use Option B stub; note in completion.
2. **Pyright / ruff CLI errors** you can't resolve in one cycle.
3. **Surface A/B/C imports fail** — sealed; do NOT modify other a2 files; escalate.
4. **Topo sort cyclic-dep detection logic confusion** — escalate; will provide clarification.
5. **Field invention temptation in Surface A/B/C models** — STOP and escalate.
6. **State invention temptation** (8 states sealed in Surface C) — STOP and escalate.
7. **/run/argus/ permission issues** — fall back to /tmp/argus-verify/ in verification harness only; production code path uses ARGUS_CONTROL_SOCK_PATH_TEMPLATE as-is.
8. **pyproject.toml modification temptation** — escalate (no new deps needed for this surface).

**Escalation routing:** ALWAYS to `tl-plugin-foundation`.

---

## 10. Definition of done

- 2 files staged (`argus/plugin/supervisor.py` + `argus/_reference_stub.py`)
- `ruff check` + `pyright` both CLI-clean
- Inline subprocess verification harness PASSES all 5 tests
- Completion STATUS_REPORT delivered per §8

PM-Argus + tl-plugin-foundation cross-cut review; on PASS, this is **Surface D → CR-A items 9 + 10 FULL PASS** (the subprocess round-trip + crash-and-restart that Surfaces B + C couldn't verify alone).

— tl-plugin-foundation (2026-05-17)
