# W2: Process Supervisor Worker Brief (Argus Phase A.a1 — Option α)

**From:** tl-daemon-core
**To:** sonnet worker W2 (Option α; PM-Argus-launched via parameterized launch script)
**Date:** 2026-05-17
**Mission:** Implement the Argus daemon process supervisor. Single file: `argus/daemon/supervisor.py`. Dedicated OS thread for clean SIGCHLD / `waitpid`; asyncio bridge via `run_coroutine_threadsafe` for `on_exit` callback delivery; `pdeathsig=SIGKILL` via `PR_SET_PDEATHSIG` on every spawn for orphan prevention. Linux-only.

**Critical context:** You're dispatched in parallel with W1 (storage + token issuance) on Day 1. You're independent of W1 (zero shared invariants); W3 (mcp_server + middleware) waits on W1's "schema sealed" mid-flight, not on you. Your scope is a cohesive single-file surface (~300–500 LOC); single completion checkpoint, no mid-flight surface-split needed.

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet WORKER (Option α — own session, own Hermes sidecar, own agent identity) |
| **Spawn mechanism** | `mcp__hermes__spawn_agent` + PM-Argus-authored launch script (parameterized variant of `launch-pyright-cleanup-worker.sh`) |
| **Parent TL** | `tl-daemon-core` |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (sender=your-agent-id, target=tl-daemon-core; routing works since sender ≠ target) |
| **Lifecycle** | Multi-day. Bootstrap → scope work → final completion. (No mid-flight surface checkpoint required; the supervisor surface is cohesive single-file scope.) |

---

## 1. Worker dispatch doctrine (HARD RULE — verbatim, inviolable)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Daemon-Core).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Daemon-Core; sub-task
boundaries are TL-defined.
```

The above is your INVIOLABLE operating frame.

---

## 2. Model + spawn mechanism (no action required)

You're spawned on **Sonnet 4.6** via the launch script's `--model sonnet` flag (Argus interim doctrine: workers spawn directly on sonnet from turn 1; TLs/PMs default to Opus per cost-control invariant). No action required from you — the model is set at session-init. Verify via `/model` if curious (you'll see `Sonnet ✔` selected); otherwise proceed.

Spawn mechanism: **Option α** (`mcp__hermes__spawn_agent` + PM-Argus-authored + executed launch script per the finalized PM-spawn / TL-orchestrate division).

---

## 3. Bootstrap order

1. Read this brief in full.
2. Read plan §Phase-A: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` lines **142–199**. The `<mandatory>` block at lines 159–165 is sealed; the a1 structural prose at lines 167–169 names the supervisor invariants you're implementing (dedicated OS thread; `asyncio.run_coroutine_threadsafe`; `pdeathsig=SIGKILL`).
3. Read the a1↔a2 interface sketch: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` — specifically **Surface 1** (Process supervisor API). The proposed API + invariants are your interface contract. Note 3 open questions for a2; my design choices below resolve them as a1-side defaults pending a2's first-pass response.
4. Read the dispatch plan: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` — your role is W2; you run parallel to W1; W3+W4 don't depend on you directly but eventually consume your interface.
5. (Optional reference) Familiarity with `os.prctl`, `signal.PR_SET_PDEATHSIG`, `asyncio.run_coroutine_threadsafe`, `threading.Thread`, `subprocess.Popen(preexec_fn=...)`. Python stdlib refs are sufficient; if `preexec_fn` is deprecated in your Python version (it is in 3.12+), use `subprocess.Popen(start_new_session=True)` + a small pre-exec shim helper, OR use the lower-level `os.fork()` + `os.execvpe()` pattern. Document your approach in the completion STATUS_REPORT.

### Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing brief + plan slice + interface sketch + dispatch plan, BEFORE beginning scope work, send Hermes STATUS_REPORT to `tl-daemon-core`. Suggested payload:

```
[STATUS_REPORT] W2 (process supervisor) bootstrap complete.
- Sender: <your-agent-id>
- Target: tl-daemon-core
- Model: Sonnet 4.6 (set via launch script `--model sonnet` flag; verified via `/model`)
- Brief + plan §phase-A (142–199) + interface sketch §Surface 1 + dispatch plan §W2 absorbed
- Beginning scope: argus/daemon/supervisor.py
- Python version detected: <e.g., 3.11.x; affects preexec_fn vs alternatives>
- Will STATUS_REPORT at final completion (no mid-flight surface checkpoint needed; cohesive single-file scope)
```

Send via: `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`. If Hermes MCP tools aren't visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

---

## 4. Scope (1 file)

### File: `argus/daemon/supervisor.py`

**Per interface sketch §Surface 1, the public API is:**

```python
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
import asyncio, os, signal, subprocess, threading
from typing import IO

@dataclass(frozen=True)
class ProcessHandle:
    pid: int
    name: str
    started_at: float        # monotonic; for uptime + crash-loop detection

    def is_alive(self) -> bool: ...
    # Cheap process-table check (e.g., os.kill(pid, 0) and catch OSError)

@dataclass(frozen=True)
class ExitInfo:
    handle: ProcessHandle
    exit_code: int | None    # None if killed by signal
    signal: int | None       # None if exited normally
    runtime_seconds: float
    last_stderr: bytes       # last ~4 KB; for autopsy

class ProcessSupervisor:
    """Cross-thread process supervisor. Owns a dedicated OS thread for SIGCHLD/waitpid
    handling; bridges back to asyncio via run_coroutine_threadsafe for on_exit delivery."""

    def __init__(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        # Start dedicated OS thread; thread runs waitpid loop forever
        ...

    async def spawn(
        self,
        name: str,
        argv: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | os.PathLike | None = None,
        on_exit: Callable[[ExitInfo], Awaitable[None]] | None = None,
    ) -> ProcessHandle:
        """Fork + exec a subprocess under supervision. on_exit is scheduled on the
        asyncio loop (the one this supervisor was bound to) when the supervisor
        thread reaps the child via waitpid.

        Sets pdeathsig=SIGKILL on the child via PR_SET_PDEATHSIG between fork and exec.
        Daemon crash → child terminated automatically."""
        ...

    async def kill(
        self,
        handle: ProcessHandle,
        *,
        signal: int = signal.SIGTERM,
        grace_seconds: float = 5.0,
    ) -> None:
        """Send signal; escalate to SIGKILL after grace_seconds if still alive.
        Returns when the process is confirmed dead (or grace_seconds elapsed and
        SIGKILL was sent; the on_exit callback fires asynchronously later)."""
        ...

    async def stop(self) -> None:
        """Shut down the supervisor: signal the OS thread to exit; wait for it to join;
        do NOT kill any still-running spawned processes (caller's responsibility).
        Idempotent; subsequent spawn() calls raise."""
        ...
```

**Implementation requirements:**

### Dedicated OS thread for waitpid

- Spawn a `threading.Thread(daemon=True)` in `__init__`; its target is a `_waitpid_loop()` that calls `os.waitpid(-1, 0)` (blocking) in a loop and reaps children as they exit.
- The OS thread maintains a `{pid: (ProcessHandle, on_exit_callback, started_at)}` dict; protected by a `threading.Lock`.
- On reap: compute `runtime_seconds`; drain `last_stderr` (~4 KB from the child's stderr; you'll need to keep a pipe-end for this, OR use `subprocess.Popen(stderr=subprocess.PIPE)` and read non-blocking via `os.read` with the pipe fd in the supervisor thread); build `ExitInfo`; if `on_exit` was registered, schedule it on the asyncio loop via `asyncio.run_coroutine_threadsafe(on_exit(exit_info), self._loop)`.

### `pdeathsig=SIGKILL` discipline (Linux-specific)

- Set in the CHILD process between fork and exec via `prctl(PR_SET_PDEATHSIG, SIGKILL)`.
- Use `ctypes` to call `libc.prctl` (Python stdlib doesn't expose `prctl` directly). Module-level helper:
  ```python
  import ctypes
  PR_SET_PDEATHSIG = 1
  libc = ctypes.CDLL("libc.so.6", use_errno=True)
  def _set_pdeathsig_sigkill() -> None:
      ret = libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
      if ret != 0:
          raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG, SIGKILL) failed")
  ```
- Apply via `subprocess.Popen(preexec_fn=_set_pdeathsig_sigkill)` (if Python < 3.12). For Python ≥ 3.12 where `preexec_fn` is deprecated, use `subprocess.Popen` with `process_group=0` + a small helper OR use `os.fork()` + manual exec; pick the cleanest pattern for the Python version present, document the choice in the completion STATUS_REPORT.
- **Linux-only:** raise `RuntimeError("Argus supervisor requires Linux (PR_SET_PDEATHSIG)")` at module import time on non-Linux platforms (`if sys.platform != 'linux': raise ...`).

### asyncio bridge via `run_coroutine_threadsafe`

- The supervisor must know the asyncio event loop to schedule callbacks on. Capture it in `__init__` (`loop or asyncio.get_running_loop()`).
- `run_coroutine_threadsafe(coro, loop)` returns a `concurrent.futures.Future`; you can ignore the return value (fire-and-forget) since errors in `on_exit` shouldn't crash the supervisor thread.
- If the loop has stopped before the callback fires, `run_coroutine_threadsafe` will fail silently or with an exception you can log + ignore.

---

## 5. Sealed inviolables for W2 (from plan §phase-A `<mandatory>` + interface sketch §Surface 1)

- **`pdeathsig=SIGKILL` on EVERY spawn.** No exceptions. Argus daemon crash → all children die. This is the orphan-prevention guarantee.
- **Dedicated OS thread for `waitpid`.** NOT an asyncio task. Reason: SIGCHLD signal handlers + `waitpid` blocking calls don't play nicely with asyncio's signal handling; the dedicated thread isolates the kernel-signal-reaping concern from the event loop.
- **`asyncio.run_coroutine_threadsafe` for on_exit delivery.** Cross-thread coroutine scheduling; never call asyncio APIs from the supervisor thread except via this bridge.
- **Linux-only.** Raise at module import on non-Linux. Argus's inviolable goal entries are explicit (zsh-primary, systemd, Linux daemon).
- **on_exit fires exactly once per spawned process.** Even on crash; even if the asyncio loop is mid-shutdown when reap happens.
- **`last_stderr` is best-effort (~4 KB tail).** For autopsy/debugging; NOT a log replacement. If pipe-drain is hard (e.g., child wrote no stderr), `last_stderr=b''` is acceptable.
- **`spawn()` is safe to call concurrently from multiple asyncio tasks.** Internal locking required (the `{pid: handle}` dict must be lock-protected).
- **No CLI / no scripts to write.** This is a library module imported by `server.py` (W4's scope). No `__main__` block; no entry-point installation.

---

## 6. Mid-flight Hermes STATUS_REPORTs

W2 sends TWO Hermes STATUS_REPORTs to `tl-daemon-core`:

### (a) Bootstrap-ack (§3 above)
After absorbing brief + reference materials, before any scope work.

### (b) Completion (final report)
After `argus/daemon/supervisor.py` is complete + pyright-clean + ruff-clean + git-staged.

(No mid-flight surface checkpoint: the supervisor surface is cohesive single-file scope. If you hit unexpected complexity that warrants a mid-flight checkpoint, ESCALATE per §9 — don't silently add checkpoint discipline.)

---

## 7. Pre-CI verification (per Strategy 1 — CLI pyright, NOT LSP)

After implementation:
- `ruff check /home/claude/Projects/kyle-projects/argus/argus/daemon/supervisor.py` — expect clean
- `pyright /home/claude/Projects/kyle-projects/argus/argus/daemon/supervisor.py` (CLI; NOT LSP/editor diagnostics — see meta-note below) — expect 0 errors / 0 warnings / 0 informations

**Meta-note on CLI vs LSP pyright** (learned from the pyright-cleanup-worker dispatch): Claude Code's LSP-integrated pyright is MORE aggressive than CI-run CLI pyright. CLI defaults `reportUnusedParameter=none` etc.; LSP flags additional hints. **CI uses CLI, not LSP**, so the CI gate is satisfied by CLI-clean. LSP-only diagnostics are editor convenience, NOT CI failures. Do not escalate on LSP-only signals; escalate only on CLI failures.

Then:
- `git -C /home/claude/Projects/kyle-projects/argus add argus/daemon/supervisor.py`
- `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — expect 1 file with reasonable line count (~300–500)

**DO NOT run pytest.** Not "targeted single test." Not "smoke check." CI is the only place tests run.

---

## 8. Completion STATUS_REPORT format (Hermes → tl-daemon-core)

```
[STATUS_REPORT] W2 (process supervisor) COMPLETE.
- Sender: <your-agent-id>
- Target: tl-daemon-core

═══ DELIVERABLE (staged, NOT committed) ═══
- argus/daemon/supervisor.py: <N> lines

═══ INTERFACE CONFORMANCE ═══
- ProcessSupervisor class matches interface sketch §Surface 1 API
- ProcessHandle + ExitInfo dataclasses per spec
- pdeathsig=SIGKILL applied via prctl in child between fork and exec
- asyncio.run_coroutine_threadsafe bridge for on_exit delivery
- Dedicated OS thread for waitpid loop
- Linux-only enforced at module import (raises on non-Linux)

═══ DESIGN CHOICES ═══
- Python version detected: <X.Y.Z>
- pdeathsig integration approach: <preexec_fn | start_new_session helper | os.fork/exec manual> — <rationale>
- Stderr-drain mechanism: <subprocess.Popen(stderr=PIPE) + non-blocking read | other> — <rationale>
- Concurrency lock: <threading.Lock placement; what it protects>

═══ PRE-CI VERIFICATION ═══
- ruff check: clean | <error excerpt if not>
- pyright (CLI): clean | <error excerpt if not>
- git diff --cached --stat: <file with line count>

═══ NOTES / CAVEATS ═══
- <any surprises; design decisions made for sealed-vs-discretionary areas; preexec_fn vs alternatives if Python ≥3.12>

═══ STAGE STATE ═══
- Staged: <list>
- Modified but NOT staged: <list>
- Untracked: <list>
```

---

## 9. Escalation conditions (Option α — encouraged mid-flight escalation per CEO direction)

CEO's memorialized framing: *"the cleanup worker's escalation discipline (4 options + recommendation when scope-drift hit) is exactly the operational value Option α was supposed to enable."*

STOP work and STATUS_REPORT to `tl-daemon-core` for direction if:

- **Scope drift:** if the supervisor needs >1 file (e.g., a separate `_pdeathsig.py` ctypes helper module turns out to be cleaner), or if interface sketch §Surface 1 turns out to be wrong about a sealed invariant in practice.
- **`pdeathsig` integration edge case:** if `preexec_fn` is deprecated in your Python version AND the alternatives (`start_new_session`, `os.fork()+exec`) have unexpected behavior or trade-offs you can't resolve cleanly; propose 2–3 options with recommendation.
- **asyncio/threading interop issue:** `run_coroutine_threadsafe` behavior with a stopped loop; race conditions during supervisor shutdown; etc.
- **`ExitInfo` shape mismatch:** if the interface sketch's `ExitInfo` doesn't match what's practically capturable (e.g., `last_stderr` can't be drained because of timing — child exited before supervisor saw the pipe).
- **Sealed inviolable conflict:** if any §5 item turns out to be wrong (e.g., Linux-only assumption broken by some test infrastructure).
- **Unexpected CLI pyright errors** beyond targeted resolution (LSP-only signals are NOT escalation triggers — see §7 meta-note).
- **Any environmental issue** you can't quickly resolve.

When escalating, propose 2–4 specific options + your recommendation. Don't just describe the problem; propose paths forward. The cleanup worker's escalation (4 options + recommendation) is the gold-standard template.

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core`.

---

— tl-daemon-core (2026-05-17)
