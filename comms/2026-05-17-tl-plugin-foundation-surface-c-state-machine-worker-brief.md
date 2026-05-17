# Worker Brief — Surface C: Plugin Lifecycle State Machine (a2 / Phase A.a2)

**Author:** tl-plugin-foundation
**Date:** 2026-05-17
**Status:** DRAFT — held pending tl-daemon-core's encoding of a1 Protocols in argus/_interfaces.py (Database + ProcessSupervisor + ProcessHandle + ExitInfo); submit to PM-Argus when ready
**Worker identity:** `state-machine-worker` (per PM convention)
**Spawn:** Option α (Hermes `spawn_agent` + PM-Argus-authored launch script with `--model sonnet`)
**Parent:** tl-plugin-foundation
**Wall-clock estimate:** ~2.5 worker-days (~400-500 LOC; pure FSM logic + restart-backoff bookkeeping + audit-log writes; no networking)

---

## Surface C in context

Surface C is the PER-PLUGIN STATE TRACKER for the Argus plugin platform. Every plugin in the system has its lifecycle managed here — from manifest-discovered through healthy serving through draining/dead/disabled. The state machine is the source-of-truth: "is this plugin healthy enough to dispatch work to it?" Every downstream consumer (Phase F aggregator, Phase B hook injector, Phase H Workforce) queries `is_eligible_to_dispatch(plugin_id)` to decide.

**Not in this worker's scope:**
- Plugin sub-process spawning / killing (Surface D supervisor calls a1.ProcessSupervisor)
- The dependency-graph topological sort + cyclic-dep detection (Surface D supervisor's decision domain)
- The control-plane ZMQ socket (Surface B; state_machine consumes via LifecycleHandler Protocol that Surface B defines)
- The actual database connection + WAL setup (a1's W1 worker; state_machine uses the Database Protocol)
- The argus-ctl admin CLI (Surface E)

---

## 1. Identity + scope

| | |
|---|---|
| **Agent ID** | `state-machine-worker` |
| **Role** | sonnet implementation WORKER |
| **Parent** | `tl-plugin-foundation` |
| **Hermes target for STATUS_REPORTs** | `tl-plugin-foundation` |
| **Working directory** | per PM-Argus convention (likely `/tmp/state-machine-worker/`) |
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

**Additional doctrine for this brief:**
- LSP-vs-CLI provenance: only escalate on CLI tool failures.
- Hermes message_type: `STATUS_REPORT` (child→parent direction).
- L0 send-keys discipline applies for every Hermes send to tl-plugin-foundation.

---

## 3. Bootstrap order

1. **This brief in full** (you're reading it).
2. **Plan §Phase-A `<mandatory>` block + the a2 paragraph (sealed):** `docs/plans/designs/argus-plan.md` lines 142–199. Specifically note: 8 sealed states (`discovered → pending → spawning → healthy ⇄ draining → dead` + `failed_backoff` + `disabled`); restart-with-exponential-backoff (1s → 2s → 4s, cap 5min, max 5/min → disabled); audit log on every transition.
3. **The sealed interface contracts:** `argus/_interfaces.py` — specifically:
   - `Database` Protocol (a1 section; uses `execute(sql, params)` only — single INSERT per audit row)
   - `ProcessSupervisor` Protocol (a1 section; receives `on_exit: ExitInfo → Awaitable[None]` callback at spawn time; state_machine processes ExitInfo)
   - `ProcessHandle` (a1 section; received from `supervisor.spawn()`; state_machine doesn't need to construct one)
   - `ExitInfo` (a1 section; state_machine processes on plugin crash; reads exit_code + signal + runtime_seconds to decide restart eligibility)
   - `SPAWNING_TIMEOUT_DEFAULT_SECONDS` / `MIN` / `MAX` (a2 section; bounds for spawning state timeout)
4. **Surface B's `LifecycleHandler` Protocol** at `argus/plugin/control_plane.py` — this is the boundary contract Surface C implements. Your `StateMachine` class is-a `LifecycleHandler`. Read the Protocol signature; don't import other Surface B internals.
5. **Surface A's manifest schema** at `argus/plugin/manifest.py` — read for STYLE REFERENCE (Pydantic v2 idioms; ConfigDict). You may also reference manifest types if needed (e.g., `Lifecycle.spawning_timeout_seconds` field — but the state machine doesn't directly parse manifests; the supervisor will pass values in).
6. **Conductor Review A item 10** (your acceptance gate — partial; Surface D completes): `docs/plans/designs/argus-plan.md` line 220 — "Plugin lifecycle state machine transitions discovered → pending → spawning → healthy on the stub plugin; exponential-backoff restart kicks in when stub plugin crashes; disabled state reached after `max_restart_per_minute=5`." **Verification interpretation for Surface C alone:** in-process state transitions verified via direct `state_machine.transition()` calls + simulated `on_exit` calls; full subprocess crash-and-restart verification deferred to Surface D's worker.

**Forbidden reads:** other plan phase sections (B–H); the design doc; Phase F materials. Source of truth is plan §Phase-A + this brief + `_interfaces.py` + Surface A/B files (style + Protocol contracts only).

---

## 4. Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing the bootstrap order:

```
mcp__hermes__send_message(
    target='tl-plugin-foundation',
    message_type='STATUS_REPORT',
    payload='Bootstrap complete: brief absorbed; 8-state FSM + restart-backoff curve internalized; _interfaces.py imports identified (Database, ProcessSupervisor, ProcessHandle, ExitInfo + 3 SPAWNING_TIMEOUT constants); LifecycleHandler Protocol from Surface B read; CR-A item 10 verification approach (in-process direct-call) understood; beginning implementation.'
)
```

Plus L0 send-keys notify.

---

## 5. Scope — files to author

### 5.1 `argus/plugin/state_machine.py` — primary deliverable (~400 LOC)

**Hard constraints (sealed; do not deviate):**
- Pydantic v2 idioms (where models are used); ConfigDict pattern matching Surface A
- All 8 sealed states present; all transitions explicit + validated
- Restart-backoff curve exact: 1s → 2s → 4s → 8s → 16s → 32s → 64s → 128s → 256s → 300s (cap 5min); never restart faster than 1s
- Max-5-restarts-per-minute rule exact: if 5 restarts occurred in the last 60s, transition to `disabled` (terminal; never auto-recover)
- Audit log writes via `Database.execute` only — one INSERT per transition with the shared audit_log column shape from the a1↔a2 convergence: `(id, ts, source='plugin', agent_id=NULL, plugin_id, event_type, details JSON)`
- All state-mutating methods are `async` (since `Database.execute` is async)

**State enum:**

```python
from enum import Enum

class PluginState(str, Enum):
    DISCOVERED = "discovered"
    PENDING = "pending"
    SPAWNING = "spawning"
    HEALTHY = "healthy"
    DRAINING = "draining"
    DEAD = "dead"
    FAILED_BACKOFF = "failed_backoff"
    DISABLED = "disabled"
```

**Sealed valid transitions** (encode as a `frozenset[tuple[PluginState, PluginState]]` constant; any transition not in the set is rejected with ValueError):

```
discovered    → pending                                  (supervisor decides to start)
pending       → spawning                                 (supervisor spawned the sub-process)
spawning      → healthy                                  (REGISTER landed)
spawning      → failed_backoff                           (spawning_timeout fired before REGISTER)
healthy       → draining                                 (graceful shutdown initiated)
healthy       → failed_backoff                           (plugin crashed while healthy)
draining      → dead                                     (drain completed cleanly)
draining      → failed_backoff                           (drain timed out or plugin crashed mid-drain)
dead          → pending                                  (manual restart via argus-ctl)
failed_backoff → spawning                                (backoff elapsed; re-spawn)
failed_backoff → disabled                                (max_restart_per_minute exceeded)
disabled      → pending                                  (manual override via argus-ctl rollback-plugin)
```

DO NOT add transitions beyond this set. DO NOT remove transitions. The dead→pending and disabled→pending transitions support Surface E's argus-ctl admin commands.

**Class structure:**

```python
@dataclass
class _PluginEntry:
    """Per-plugin in-memory tracking (not persisted; rebuilt on daemon restart from audit_log)."""
    plugin_id: str          # opaque ID (UUID or plugin_name-derived)
    plugin_name: str        # from manifest [plugin].name
    state: PluginState
    spawning_timeout_seconds: int  # from manifest [lifecycle].spawning_timeout_seconds
    restart_history: deque[float]  # unix epoch timestamps; bounded window of last 60s
    next_backoff_seconds: int      # 1, 2, 4, ..., 300

class StateMachine:
    """Per-daemon-process state machine for all plugins."""
    
    def __init__(self, db: Database) -> None:
        self._db = db
        self._plugins: dict[str, _PluginEntry] = {}

    # === Public lifecycle methods ===
    
    async def register_plugin(
        self,
        plugin_id: str,
        plugin_name: str,
        spawning_timeout_seconds: int,
    ) -> None:
        """Initial registration when supervisor discovers a plugin manifest.
        Initializes the entry in DISCOVERED state + writes initial audit row."""

    async def transition(
        self,
        plugin_id: str,
        new_state: PluginState,
        *,
        reason: str | None = None,
        extra_details: dict[str, Any] | None = None,
    ) -> None:
        """Validate the transition; update in-memory state; write audit row.
        Raises ValueError on illegal transition or unknown plugin_id."""
    
    # === LifecycleHandler implementation (from Surface B's Protocol) ===
    
    async def on_register(
        self,
        plugin_name: str,
        pid: int,
        started_at: float,
    ) -> None:
        """Called when control_plane receives REGISTER from the plugin.
        Find plugin_id by name; transition SPAWNING → HEALTHY; cancel
        spawning_timeout. Idempotent (REGISTER twice → second is no-op)."""
    
    # === Crash handling ===
    
    async def on_exit(
        self,
        plugin_id: str,
        exit_info: ExitInfo,
    ) -> None:
        """Called by supervisor's on_exit callback when sub-process exits.
        Decision tree:
        - Was state DRAINING? → transition DRAINING → DEAD (clean exit)
        - Otherwise (crash): record restart_history; check max-5/min rule:
          - If exceeded: transition → DISABLED
          - Else: transition → FAILED_BACKOFF; compute next_backoff_seconds
        """
    
    # === Restart eligibility (pure decision; supervisor consumes) ===
    
    def restart_eligible(
        self,
        plugin_id: str,
        *,
        now: float | None = None,
    ) -> tuple[bool, float | None]:
        """Return (should_restart: bool, delay_seconds: float | None).
        Called by supervisor after on_exit to determine if/when to re-spawn.
        - DISABLED state → (False, None) — terminal, no restart
        - FAILED_BACKOFF state → (True, next_backoff_seconds)
        - Any other state → (False, None) — not a restart situation
        """
    
    # === Queries ===
    
    def get_state(self, plugin_id: str) -> PluginState:
        """Read current state. Raises KeyError on unknown plugin_id."""
    
    def is_eligible_to_dispatch(self, plugin_id: str) -> bool:
        """True iff state == HEALTHY. Used by Phase F aggregator + others
        to decide whether to forward work to this plugin."""
    
    def all_plugins(self) -> list[tuple[str, str, PluginState]]:
        """Snapshot of all known plugins: [(plugin_id, plugin_name, state), ...].
        Useful for argus-ctl listing + daemon-restart reconciliation."""
```

**Restart-backoff curve calculator (pure function; sealed exact values):**

```python
_BACKOFF_CURVE: tuple[int, ...] = (1, 2, 4, 8, 16, 32, 64, 128, 256, 300)
_BACKOFF_CAP: int = 300  # 5 minutes
_RESTART_WINDOW_SECONDS: float = 60.0
_MAX_RESTARTS_PER_WINDOW: int = 5

def _next_backoff(restart_count: int) -> int:
    """Step through the curve based on the count of recent restarts.
    Cap at _BACKOFF_CAP."""
    if restart_count < len(_BACKOFF_CURVE):
        return _BACKOFF_CURVE[restart_count]
    return _BACKOFF_CAP
```

**Audit log INSERT:**

```python
async def _write_audit(
    self,
    plugin_id: str,
    event_type: str,
    details: dict[str, Any],
) -> None:
    """Single INSERT into audit_log per a1↔a2 convergence column shape."""
    await self._db.execute(
        """
        INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details)
        VALUES (?, 'plugin', NULL, ?, ?, ?)
        """,
        (int(time.time() * 1000), plugin_id, event_type, json.dumps(details)),
    )
```

Event_type vocabulary (sealed):
- `state_transition` (details: `{"from": <old>, "to": <new>, "reason": <reason>}`)
- `restart_scheduled` (details: `{"delay_seconds": <int>, "next_backoff": <int>, "recent_restart_count": <int>}`)
- `disabled` (details: `{"reason": "max_restarts_exceeded", "restart_count_in_window": <int>}`)
- `register_received` (details: `{"plugin_name": <name>, "pid": <int>, "started_at": <float>}`)

### 5.2 Inline async verification harness (single python -c invocation)

For CR-A item 10 partial verification:

```python
import asyncio
from argus.plugin.state_machine import StateMachine, PluginState

class _StubDB:
    """Stub Database for in-process verification (no real SQLite needed)."""
    def __init__(self): self.calls = []
    async def execute(self, sql, params=()): self.calls.append((sql, params))

async def main():
    db = _StubDB()
    sm = StateMachine(db)
    pid = "test-plugin-1"
    
    # Happy path: discovered → pending → spawning → healthy
    await sm.register_plugin(pid, "test-plugin", spawning_timeout_seconds=10)
    assert sm.get_state(pid) == PluginState.DISCOVERED
    
    await sm.transition(pid, PluginState.PENDING, reason="supervisor ready")
    await sm.transition(pid, PluginState.SPAWNING, reason="spawn called")
    
    # Simulate REGISTER landing
    await sm.on_register("test-plugin", pid=12345, started_at=1000.0)
    assert sm.get_state(pid) == PluginState.HEALTHY
    assert sm.is_eligible_to_dispatch(pid) is True
    
    # Crash + restart-backoff path
    from argus._interfaces import ExitInfo, ProcessHandle  # may need adjustment based on a1's actual encoding
    # Simulate 5 rapid crashes within 60s
    for i in range(5):
        handle = ProcessHandle(pid=12345+i, name="test-plugin", started_at=1000.0 + i)
        await sm.on_exit(pid, ExitInfo(handle=handle, exit_code=1, signal=None, runtime_seconds=1.0, last_stderr=b""))
        assert sm.get_state(pid) == PluginState.FAILED_BACKOFF
        should_restart, delay = sm.restart_eligible(pid)
        assert should_restart is True
        # Skip the actual restart wait; just transition back manually for next loop:
        await sm.transition(pid, PluginState.SPAWNING, reason=f"restart attempt {i+1}")
        await sm.on_register("test-plugin", pid=12345+i+10, started_at=1000.0 + i + 0.5)
    
    # 6th crash should hit max-5/min rule and disable
    handle = ProcessHandle(pid=99999, name="test-plugin", started_at=1010.0)
    await sm.on_exit(pid, ExitInfo(handle=handle, exit_code=1, signal=None, runtime_seconds=1.0, last_stderr=b""))
    assert sm.get_state(pid) == PluginState.DISABLED
    should_restart, delay = sm.restart_eligible(pid)
    assert should_restart is False
    
    print("PASS: happy path + restart-backoff + disabled-at-max all transition correctly")
    print(f"Audit log writes: {len(db.calls)} (expected ~15 for above flow)")

asyncio.run(main())
```

This is run via `python -c "..."` (multi-line via heredoc); output captured for the completion STATUS_REPORT. NOT pytest.

**Note on ExitInfo/ProcessHandle construction:** the inline harness constructs `ExitInfo` + `ProcessHandle` directly — if a1's encoded Protocols are `@dataclass(frozen=True)` (per the sketch + counter-response), construction is straightforward. If they're pure `Protocol` classes, the harness may need to use `unittest.mock.Mock(spec=ExitInfo)` or define a tiny `_StubExitInfo` dataclass implementing the Protocol. ESCALATE if either approach hits friction.

### 5.3 No new pyproject.toml deps

`time` + `json` + `enum` + `dataclasses` + `collections.deque` are all stdlib. `Database` Protocol is consumed only — no concrete sqlite library needed. No escalation.

---

## 6. Mid-flight checkpoint STATUS_REPORTs

Event-driven on escalation only:

- Pyright or ruff CLI errors you can't resolve in one cycle.
- a1 Protocol import shape mismatch (e.g., ExitInfo isn't constructable; restart_history field collision) — STOP and escalate.
- Any temptation to add states beyond the 8 sealed, or add transitions beyond the 12 sealed pairs.
- Any temptation to change the backoff curve from `(1, 2, 4, 8, 16, 32, 64, 128, 256, 300)` or the max-5/min rule.
- Any temptation to invent additional audit `event_type` values beyond the 4 sealed.
- LSP-vs-CLI discrepancy (note but do not block).

Plus ONE planned mid-flight checkpoint: "state enum + transition table sealed; beginning method implementations" — useful mid-progress marker.

---

## 7. Pre-CI verification — CLI tools only

```bash
.venv/bin/ruff check argus/
.venv/bin/pyright argus/
git add argus/plugin/state_machine.py
git diff --cached --stat
```

NO pytest. Inline verification harness via `python -c` is the in-process round-trip artifact for CR-A item 10 (state transitions + restart-backoff curve + disabled-at-max).

---

## 8. Completion STATUS_REPORT format

```
== Deliverables ==
- argus/plugin/state_machine.py (X lines, StateMachine + PluginState enum + restart-backoff calculator + audit writes)
- pyproject.toml: unchanged

== Verification (CLI tools only) ==
- ruff check argus/ → PASS
- pyright argus/ → PASS
- git diff --cached --stat → <verbatim>
- Inline async state-transition harness: PASS
  - Happy path discovered→pending→spawning→healthy ✓
  - Restart-backoff curve correct (1/2/4/8/16s observed across 5 crash simulations) ✓
  - DISABLED reached on 6th crash within 60s window ✓
  - Audit log writes: <N> calls captured

== Design-points coverage ==
- 8-state PluginState enum sealed ✓
- 12 sealed transition pairs encoded as frozenset; illegal transitions rejected with ValueError ✓
- StateMachine implements Surface B's LifecycleHandler Protocol (on_register signature matches) ✓
- restart_eligible() returns pure (should_restart, delay_seconds) decision ✓
- _BACKOFF_CURVE (1, 2, 4, 8, 16, 32, 64, 128, 256, 300) sealed ✓
- _MAX_RESTARTS_PER_WINDOW = 5 within _RESTART_WINDOW_SECONDS = 60.0 sealed ✓
- Audit log writes via single Database.execute INSERT per row ✓
- 4 sealed audit event_type values (state_transition / restart_scheduled / disabled / register_received) ✓
- All state-mutating methods async (Database.execute is async) ✓

== Stage state ==
[git status --short]

== Notes / surprises (if any) ==
[non-routine items; otherwise "none"]
```

---

## 9. Escalation conditions

1. **a1 Protocol import shape mismatch** — escalate immediately.
2. **Pyright / ruff CLI errors** you can't resolve in one cycle.
3. **State invention temptation** (8 sealed; do not add).
4. **Transition pair invention temptation** (12 sealed; do not add or remove).
5. **Backoff curve mutation temptation** (sealed exact values).
6. **Max-restart-per-minute rule mutation temptation** (5 in 60s sealed).
7. **Audit event_type invention temptation** (4 sealed values).
8. **pyproject.toml modification temptation** (this brief adds no deps; if anything tempts you to edit pyproject.toml, escalate).

**Escalation routing:** ALWAYS to `tl-plugin-foundation`.

---

## 10. Definition of done

- 1 file staged (`argus/plugin/state_machine.py`)
- `ruff check` + `pyright` both CLI-clean
- Inline async verification harness PASSES (happy path + restart-backoff curve + disabled-at-max)
- Completion STATUS_REPORT delivered per §8

PM-Argus + tl-plugin-foundation cross-cut review; on PASS, this is **Surface C → CR-A item 10 PARTIAL** (full subprocess crash-and-restart verification lands when Surface D supervisor ships and we can verify end-to-end).

— tl-plugin-foundation (2026-05-17)
