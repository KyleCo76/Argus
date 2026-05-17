# Phase A — a1↔a2 Interface Sketch (a1-side first-pass)

**Author:** tl-daemon-core (a1 lead)
**Date:** 2026-05-17
**Status:** DRAFT for joint convergence with TL-Plugin-Architecture/Plugin-Foundation (a2 lead, not yet spawned)
**Cleared by:** PM-Argus (post-CEO doctrine call, while a1 build dispatches are gated on first-α-success)

---

## Purpose

Per plan §Phase-A guidance: a1 + a2 sub-parallel after Day 1 interface convergence. This memo is a1's first-pass to anchor the convergence discussion — a2 reacts to it; PM-Argus convenes joint sync; we land final contracts before parallel worker dispatch begins on either side.

**Three interfaces in scope:**
1. Process supervisor API (a1 owns; a2 consumes for plugin spawn)
2. SQLite connection pool semantics (a1 owns; a2 consumes for plugin/registry persistence)
3. Control-plane socket creation hooks (a2 owns; a1's supervisor cooperates at spawn)

**Out of scope here** (a2 internal): TOML manifest schema, ZMQ-UDS wire format, lifecycle state machine transitions, dependency graph topology, restart-backoff curves. Those are a2's domain entirely — a1 only needs the spawn + persistence + socket-handoff hooks called out below.

---

## Surface 1 — Process Supervisor API (a1 → a2 consumes)

### Sealed from a1's side (Phase A mandatory)

- Supervisor runs in a **dedicated OS thread** (so SIGCHLD / `waitpid` work cleanly without interfering with the asyncio loop)
- Cross-thread comms: `asyncio.run_coroutine_threadsafe` to deliver lifecycle events back into the event loop
- Every spawned sub-process gets **`pdeathsig=SIGKILL`** (`prctl(PR_SET_PDEATHSIG, SIGKILL)`) at fork moment — daemon crash → child plugin terminated automatically

### Proposed Python surface (in `argus/daemon/supervisor.py`)

```python
@dataclass(frozen=True)
class ProcessHandle:
    pid: int
    name: str          # caller-supplied identifier; surfaces in audit log + logs
    started_at: float  # monotonic; for uptime + crash-loop detection

    def is_alive(self) -> bool: ...  # cheap process-table check via /proc/<pid>/stat

@dataclass(frozen=True)
class ExitInfo:
    handle: ProcessHandle
    exit_code: int | None       # None if killed by signal
    signal: int | None          # None if exited normally
    runtime_seconds: float
    last_stderr: bytes          # last ~4 KB of stderr (drained in supervisor)

class ProcessSupervisor:
    async def spawn(
        self,
        name: str,
        argv: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | os.PathLike | None = None,
        on_exit: Callable[[ExitInfo], Awaitable[None]] | None = None,
    ) -> ProcessHandle:
        """Fork + exec a sub-process under supervision. on_exit is scheduled on the
        asyncio loop when the supervisor thread reaps the child."""

    async def kill(
        self,
        handle: ProcessHandle,
        *,
        signal: int = signal.SIGTERM,
        grace_seconds: float = 5.0,
    ) -> None:
        """Send signal; escalate to SIGKILL after grace_seconds if still alive."""
```

### Invariants a1 guarantees

- `spawn()` is safe to call concurrently from multiple asyncio tasks
- `on_exit` fires exactly once per spawned process (even on crash)
- `last_stderr` is best-effort (~4 KB tail; for autopsy/debugging — not a log replacement)
- `stdin` / `stdout` are **NOT exposed** through this API by default; if a2 needs them, see Open Q1

### Open questions for a2

- **Q1 (stdio):** Does a2 want `stdin`/`stdout` as IO handles in `ProcessHandle`, or is the design that plugins talk ONLY over the ZMQ-UDS control-plane (Surface 3) and the supervisor never touches plugin stdio beyond stderr-draining? My read of plan §phase-A is the latter (`stdio_client` framing is for plugin-internal MCP, not supervisor-mediated) — confirm?
- **Q2 (ExitInfo):** Is the shape above sufficient for a2's state-machine inputs (lifecycle.priority, restart-backoff bookkeeping)?
- **Q3 (restart):** Restart-with-exponential-backoff is a2's state-machine concern, not the supervisor's, correct? Supervisor just reports exits; a2 decides whether/when to re-spawn. Confirm.

---

## Surface 2 — SQLite Connection Pool Semantics (a1 → a2 consumes)

### Sealed from a1's side (Phase A mandatory)

- **WAL mode + `busy_timeout=5000`** (concurrent readers don't block; one writer at a time; 5s wait on lock contention before raising)
- Schema migrations run at daemon startup (a1 owns the initial migration sequence; failed migrations → daemon fails to reach `sd_notify` ready)
- Database file location: `/var/lib/argus/argus.db` (or `$XDG_DATA_HOME/argus/argus.db` for user-mode systemd) — finalized in `argus/db/schema.py`

### Proposed Python surface (in `argus/db/__init__.py`)

```python
async def get_db() -> Database:
    """Returns the process-singleton Database. First call initializes the
    connection + runs pending migrations."""

class Database:
    async def execute(self, sql: str, params: Sequence = ()) -> None: ...
    async def fetch_one(self, sql: str, params: Sequence = ()) -> Row | None: ...
    async def fetch_all(self, sql: str, params: Sequence = ()) -> list[Row]: ...

    def transaction(self) -> AsyncContextManager[None]:
        """Begin/commit/rollback wrapped. Use:
           async with db.transaction():
               await db.execute(...)
               await db.execute(...)
        """
```

### Schema ownership (proposed split)

- **a1 tables** (definitively): `sessions`, `audit_log`, `retention_buckets`
- **a2 tables** (definitively): `plugins`, `plugin_state`, `plugin_restart_history` (or whatever a2's state machine needs)

### How a2 delivers its tables to a1's migrator (proposed)

a2 provides a `migrations/` directory under `argus/plugin/migrations/`. a1's migrator discovers + applies migrations in lexicographic order at startup, namespacing them by package origin. Migration files are SQL with header metadata:

```sql
-- migration: 0001_plugins_initial
-- owner: a2
-- depends_on: [0001_core_initial]
CREATE TABLE plugins (...);
```

a1's migrator tracks applied migrations in a `_migrations` table; idempotent re-apply.

### Open questions for a2

- **Q1 (delivery mechanism):** Discovery-based migrations directory (above) vs explicit DDL injection at startup (a2's package exposes a `get_migrations() -> list[Migration]` function a1 calls)?
- **Q2 (audit log sharing):** Does a2 share `audit_log` with a discriminator column (e.g., `source = 'core' | 'plugin'`) or want its own `plugin_audit_log`? My preference: share (single chronological view across all daemon events is more useful for forensics); a2 may have a reason to split.
- **Q3 (async backend):** I'm assuming `aiosqlite` under the hood. Acceptable, or do you need raw `sqlite3` + `asyncio.to_thread` to avoid a dep?

---

## Surface 3 — Control-Plane Socket Creation Hooks (a2 owns; a1 cooperates)

### Context

a2 owns the ZMQ-UDS control-plane (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN / SUBSCRIBE / MIDDLEWARE_*). Per-plugin Unix Domain Socket. a1's supervisor handles the actual process spawn — needs to know the socket path so the plugin's environment can carry it.

### Two design alternatives

- **(A) a2 creates the UDS socket pre-spawn; passes path to a1's `spawn()` via `env={"ARGUS_CONTROL_SOCK": socket_path}`.** Plugin connects to the socket on startup. a1's supervisor never touches the socket lifecycle.
- **(B) a2 registers a socket-factory callback with a1's supervisor; a1 invokes the callback just-in-time at spawn moment to get a socket path.** Inverts the layering — supervisor calls into a2.

### a1's preference: **(A)**

- Cleaner layering — a2 owns the entire socket lifecycle (create, bind, accept, close); a1's supervisor is socket-agnostic
- Avoids inversion-of-control between layers (a1 doesn't need to know a2 exists)
- (B) buys nothing concrete unless a2 has a specific lifecycle reason (abstract sockets? systemd socket activation? unlikely for v1)

### Suggested env-var convention

```
ARGUS_CONTROL_SOCK=/run/argus/plugins/<plugin-name>/control.sock
```

Path convention is a2's call; a1 just passes the env-var through unmodified.

### Open questions for a2

- **Q1:** Confirm (A) is acceptable? Any reason (B) is required?
- **Q2:** Env-var convention name — `ARGUS_CONTROL_SOCK` works for me; you may prefer something else.
- **Q3:** Does a1's supervisor need to do anything socket-aware (e.g., wait for plugin to connect before reporting `healthy`), or is the connect-handshake entirely a2's state-machine domain (a2 transitions `spawning → healthy` when REGISTER lands on the socket)?

---

## Sealed vs Negotiable Summary

### Sealed from a1 (Phase A mandatory; do not negotiate)

- SQLite WAL + `busy_timeout=5000`
- Process supervisor in dedicated OS thread + `asyncio.run_coroutine_threadsafe` bridge
- `pdeathsig=SIGKILL` on every spawn
- Schema migrations run at daemon startup before `sd_notify` ready
- TCP-localhost-only bind for the HTTP server (orthogonal to this memo, but worth restating since it gates all of a2's plugin-mediated MCP traffic too)

### Negotiable (shape can shift per a2's needs)

- Exact Python API method signatures (named args, return types, decorator vs context manager)
- stdio handling (Surface 1 Q1)
- ExitInfo shape (Surface 1 Q2)
- Schema delivery mechanism (Surface 2 Q1)
- audit_log sharing vs splitting (Surface 2 Q2)
- async-sqlite library choice (Surface 2 Q3)
- Socket creation lifecycle (Surface 3 Q1)
- Env-var convention name (Surface 3 Q2)
- Spawning-vs-healthy handshake responsibility (Surface 3 Q3)

---

## Convergence Procedure (proposed)

1. **a2 TL spawn** (after first-α-success unlocks the gate per CEO direction)
2. **a2 reads this memo** during their bootstrap; their first dispatch direction from PM-Argus references it
3. **a2 first-pass response memo** at the same location pattern (e.g., `phase-a-a1-a2-interface-sketch-a2-response.md`) — surfaces counter-proposals + answers to open questions
4. **PM-Argus convenes joint sync** (Hermes round-trip or shared doc) to land final contracts
5. **Both TLs encode final contracts as Python type stubs** (e.g., `argus/_interfaces.py` with `Protocol` classes) before implementation kicks off
6. From there, a1 and a2 dispatch parallel workers safely (each worker sees stable contracts)

The contracts encoded in step 5 are SEALED from worker-dispatch onward — schema/signature changes require both TLs to coordinate via PM-Argus.

---

## Notes for future readers

- This memo is **a1-side first-pass**. It's not authoritative; a2 has equal voice in the final contracts.
- The `<mandatory>` block from plan §Phase-A is sealed; everything else here is in service of those constraints, not in tension with them.
- Worker briefs (sonnet workers building the actual code) should reference the FINAL contracts (post-convergence type stubs at `argus/_interfaces.py`), not this draft.

— tl-daemon-core (2026-05-17)
