# W4: Daemon Entry + systemd_notify Worker Brief (Argus Phase A.a1 — Option α)

**From:** tl-daemon-core
**To:** sonnet worker W4 (Option α; PM-Argus-launched via parameterized launch script)
**Date:** 2026-05-17
**Mission:** Implement the Argus daemon's integration layer — the daemon process entry point that wires W1's database + W2's supervisor + W3's MCP-over-HTTP server together, runs uvicorn, and fires `sd_notify("READY=1")` AFTER the HTTP server is accepting + SQLite is open. Two files: `argus/daemon/server.py` (main entry; orchestrates startup) + `argus/daemon/systemd_notify.py` (`sd_notify` helper).

**Critical context:** You're the FINAL a1-build worker. W1 (storage + token issuance), W2 (process supervisor), and W3 (mcp_server + middleware) have all COMPLETED + are staged. Your job is integration — compose their outputs into a runnable daemon. Your completion is what closes out a1 Surface A and upgrades multiple CR-A items from PARTIAL to FULL PASS (items 1, 3, 5). After your completion, only Conductor Review A aggregate hand-off to PM-Argus remains for a1 phase-gate.

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet WORKER (Option α — own session, own Hermes sidecar, own agent identity) |
| **Spawn mechanism** | `mcp__hermes__spawn_agent` + PM-Argus-authored launch script (`--model sonnet`; double-Enter dialog-dismiss patched; pre-flight venv import check) |
| **Parent TL** | `tl-daemon-core` |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (sender=your-agent-id, target=tl-daemon-core; routing works since sender ≠ target) |
| **Lifecycle** | Single-day. Bootstrap → integration work → final completion. (No mid-flight surface checkpoint required; cohesive 2-file integration scope.) |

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

You're spawned on **Sonnet 4.6** via the launch script's `--model sonnet` flag (Argus interim doctrine: workers spawn directly on sonnet from turn 1). No action required — model is set at session-init. Verify via `/model` if curious; otherwise proceed.

Spawn mechanism: **Option α** (`mcp__hermes__spawn_agent` + PM-Argus-authored + executed launch script per the finalized PM-spawn / TL-orchestrate division). PM has pre-flight-verified your dep imports (mcp + starlette + uvicorn + aiosqlite all resolve via project venv) before token issuance.

---

## 3. Bootstrap order

1. Read this brief in full.
2. Read plan §Phase-A: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` lines **142–199** (the `<mandatory>` block at 159–165 is sealed; the a1 structural prose at 167–169 describes the daemon-entry-with-sd_notify layer you're building).
3. Read Conductor Review A: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` lines **201–236** — your completion is what makes items 1, 3, 5 verifiable end-to-end.
4. Read dispatch plan §W4: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` — your role + position in the critical path (W1 + W2 + W3 → **W4** → CR-A aggregate).
5. **Read all upstream worker outputs (sealed concrete):**
   - W1: `argus/db/__init__.py` (`Database` class + `get_db()` singleton — your startup calls `await get_db(db_path="...")` ONCE; subsequent calls return singleton) + `argus/daemon/token_issuer.py` (you don't directly call token_issuer; W3's middleware does; but you may want to know what's there for daemon-level token management if a daemon-level admin CLI is ever added)
   - W2: `argus/daemon/supervisor.py` (`ProcessSupervisor` class + `ProcessHandle` + `ExitInfo` — your startup instantiates the supervisor; pass to a2-plugin-system later via module-level singleton or app.state)
   - W3: `argus/daemon/mcp_server.py` (`create_mcp_server(daemon_port) -> Starlette` factory + `XArgusTokenAuthMiddleware` — your startup calls `await create_mcp_server(daemon_port)` and passes the returned Starlette app to uvicorn)
6. **Read encoded Protocols:** `/home/claude/Projects/kyle-projects/argus/argus/_interfaces.py` — your code uses `Database` Protocol and `ProcessSupervisor` Protocol; concrete classes from W1 + W2 satisfy them.
7. **Read sd_notify docs (informational):** systemd's `sd_notify(3)` semantics. The protocol: read `NOTIFY_SOCKET` env-var (set by systemd Type=notify service launch); write `READY=1\n` to the unix domain socket at that path; systemd transitions service status to `active` on receipt. Stateless protocol; no response. Python implementation typically uses `socket.socket(AF_UNIX, SOCK_DGRAM)` + `sock.sendto(b"READY=1\n", NOTIFY_SOCKET)`. If `NOTIFY_SOCKET` is unset (e.g., running outside systemd), `sd_notify()` should be a no-op (log + return) so the daemon works in dev environments.
8. **Read URL-path fallback memo (informational):** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` — W3 already factored token extraction for v2; your `server.py` doesn't need to change for URL-path mode (config-knob driven from middleware side). But know that the design is receptive.

### Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing brief + reference materials, BEFORE beginning scope work, send Hermes STATUS_REPORT to `tl-daemon-core`. Suggested payload:

```
[STATUS_REPORT] W4 (server.py + systemd_notify.py) bootstrap complete.
- Sender: <your-agent-id>
- Target: tl-daemon-core
- Model: Sonnet 4.6 (set via launch script `--model sonnet` flag; verified via `/model`)
- Brief + plan §phase-A (142–199) + Conductor Review A (201–236) + dispatch plan §W4 + W1 db code + W2 supervisor.py + W3 mcp_server.py + _interfaces.py + sd_notify ref + url-path-fallback.md absorbed
- Beginning scope: argus/daemon/systemd_notify.py + argus/daemon/server.py
- Sealed inputs accepted (systemd Type=notify; sd_notify("READY=1") AFTER http+sqlite both ready; TCP-localhost bind 127.0.0.1; integration: W1 db + W2 supervisor + W3 mcp_server composed at startup)
- Startup sequence design: <brief — e.g., "Starlette lifespan handler fires sd_notify in on_startup callback after db.get_db() + supervisor init + uvicorn ready">
- Will STATUS_REPORT at final completion (no mid-flight surface checkpoint; cohesive 2-file integration scope)
```

Send via: `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`. If Hermes MCP tools aren't visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

---

## 4. Scope (2 files)

### File 1: `argus/daemon/systemd_notify.py`

**Per plan §Phase-A `<mandatory>` + systemd sd_notify(3) semantics:**

```python
"""sd_notify helper for systemd Type=notify service integration.

Argus daemon is a systemd Type=notify service; on startup, after the HTTP
server is accepting connections AND the SQLite database is open, the daemon
must signal readiness via sd_notify("READY=1"). systemd then transitions
the service state to 'active' and (if applicable) starts any units that
depend on argus.service.

Protocol (sd_notify(3)):
  - Read NOTIFY_SOCKET env-var (set by systemd to the notification socket path)
  - Write 'READY=1\n' (or other status states like 'STOPPING=1', 'STATUS=...')
    to the UDS at that path via SOCK_DGRAM
  - Stateless; no response expected

Behavior outside systemd:
  - NOTIFY_SOCKET unset → no-op (log debug + return); allows daemon to run
    in dev environments without systemd
"""
```

**API:**

```python
def sd_notify(state: str) -> None:
    """Send a state notification to systemd via NOTIFY_SOCKET.

    state: the notification payload (e.g., 'READY=1', 'STOPPING=1', 'STATUS=...').

    No-op if NOTIFY_SOCKET env-var is unset.
    Raises OSError if NOTIFY_SOCKET is set but the socket write fails.
    """
    ...
```

Worker chooses internal implementation. ~30-50 LOC typical.

### File 2: `argus/daemon/server.py`

**Main entry: orchestrates startup; runs uvicorn; fires sd_notify when ready.**

#### Startup sequence (sealed ordering)

1. **Database init** — `db = await get_db(db_path=...)` (W1's singleton; first call applies pending migrations from both `argus/db/migrations/` and `argus/plugin/migrations/`). `db_path` should be configurable (recommend: `argus.db` file in a daemon-config-defined data dir like `/var/lib/argus/` for production or `$XDG_DATA_HOME/argus/` for user-mode systemd; suggested env-var `ARGUS_DATA_DIR`; default to a sensible local path with mkdir if needed).
2. **Process supervisor init** — `supervisor = ProcessSupervisor()` (W2's class; needs the asyncio loop bound — get via `asyncio.get_running_loop()`). Stash on a module-level singleton or app state for downstream plugin work (a2's domain to consume; you just initialize + make-available).
3. **MCP server factory** — `app = await create_mcp_server(daemon_port=...)` (W3's factory; returns Starlette ASGI app with `XArgusTokenAuthMiddleware` wired). `daemon_port` should be configurable (recommend env-var `ARGUS_PORT`; default to a non-privileged port like 8765).
4. **Uvicorn run** — `uvicorn.run(app, host="127.0.0.1", port=daemon_port, lifespan="on")`. **The `host="127.0.0.1"` is INVIOLABLE.** No `0.0.0.0`. No external interface binding.
5. **sd_notify timing — CRITICAL:** `sd_notify("READY=1")` MUST fire AFTER HTTP server is accepting AND SQLite is open. Recommended pattern: use Starlette's lifespan handler (FastAPI-style) — `app.router.lifespan_context = lifespan_function` — and fire sd_notify in the lifespan's `on_startup` callback after step 1 (db) is done and Starlette is ready to accept connections. The lifespan startup runs AFTER uvicorn binds the socket; correct timing.

#### CLI entry

The module should be invokable as `python -m argus.daemon.server` (typical systemd ExecStart pattern). Use `argparse` (or click if you prefer) for any startup args (port override, db path override). Or no CLI args — env-var configuration only. Worker chooses.

#### Module exports

- `main()` function — entry point
- `if __name__ == "__main__": main()` — module-as-script support

#### Recommended file structure (worker may diverge with rationale)

```python
"""Argus daemon entry point.

Wires W1 (storage + token), W2 (supervisor), W3 (MCP-over-HTTP) into a
runnable systemd Type=notify service. Binds TCP-localhost only. Fires
sd_notify("READY=1") via Starlette lifespan handler after HTTP + SQLite
are both ready.
"""

# Imports
from argus.db import get_db
from argus.daemon.supervisor import ProcessSupervisor
from argus.daemon.mcp_server import create_mcp_server
from argus.daemon.systemd_notify import sd_notify
# ...

# Configuration (env-var or default)
DEFAULT_DB_PATH = ...
DEFAULT_PORT = 8765

# Lifespan handler that fires sd_notify after db + http both ready
@asynccontextmanager
async def lifespan(app):
    # Already-initialized db (call get_db with path)
    await get_db(db_path=...)
    # Already-initialized supervisor
    # Already-initialized mcp_server (passed to uvicorn as app)
    # Now uvicorn has bound the socket + Starlette is ready
    sd_notify("READY=1")
    yield
    # Shutdown: sd_notify("STOPPING=1"); supervisor.stop(); db close
    sd_notify("STOPPING=1")

async def build_app() -> Starlette:
    """Build the Starlette app with lifespan handler wired."""
    app = await create_mcp_server(daemon_port=DEFAULT_PORT)
    app.router.lifespan_context = lifespan  # or similar pattern
    return app

def main() -> None:
    """CLI entry. Parses args (if any), runs uvicorn."""
    asyncio.run(...)  # or use uvicorn.run() directly
    ...

if __name__ == "__main__":
    main()
```

The above is a sketch; worker structures concretely. Estimated 150-250 LOC for server.py.

---

## 5. Sealed inviolables for W4 (from plan §Phase-A `<mandatory>` + Phase 3 Decision 1)

- **systemd Type=notify service.** Daemon signals readiness via `sd_notify("READY=1")`. `sd_notify` happens AFTER HTTP server accepting + SQLite open.
- **TCP-localhost bind ONLY.** `host="127.0.0.1"`. No `0.0.0.0`. No external interface binding configuration. This is the same invariant W3 documented; W4 enforces it at the uvicorn.run() call site.
- **`mcp.server.lowlevel.Server` (NOT FastMCP)** — W3 handles this; W4 just uses W3's factory output.
- **Use W1 + W2 + W3 outputs** — do NOT reimplement database, supervisor, or mcp_server logic. Compose existing modules. If you discover a real gap (e.g., a required helper not in W1/W2/W3), STATUS_REPORT before adding code in W4 that arguably belongs upstream.
- **Lifespan ordering:** db.get_db() + supervisor init MUST complete BEFORE sd_notify("READY=1") fires. Starlette lifespan startup callback is the natural sync point.
- **sd_notify outside systemd = no-op** (dev environments without `NOTIFY_SOCKET` should still run the daemon without error).

---

## 6. Mid-flight Hermes STATUS_REPORTs

W4 sends TWO Hermes STATUS_REPORTs to `tl-daemon-core`:

### (a) Bootstrap-ack (§3 above)
After absorbing brief + reference materials, before any scope work.

### (b) Completion (final report — §8 below)
After both files complete + pyright-clean + ruff-clean + git-staged.

(No mid-flight surface checkpoint — cohesive 2-file integration scope. If you hit unexpected complexity warranting a checkpoint, ESCALATE per §9 — don't silently add checkpoint discipline.)

### Hermes wake hygiene (banked operational note)

Wake notifications may re-fire on stale wake_ids. Don't loop on spurious wake echoes. Verify actual inbox state via `cat /run/hermes/<your-agent-id>/pending-messages.json` — empty `[]` means inbox truly empty regardless of wake count. Idempotent-safe `read_message` attempts on stale wake_ids return `not found or already read`; harmless.

---

## 7. Pre-CI verification (per Strategy 1 — CLI tools only, NOT LSP)

After implementation:

- `ruff check /home/claude/Projects/kyle-projects/argus/argus/daemon/server.py /home/claude/Projects/kyle-projects/argus/argus/daemon/systemd_notify.py` — expect clean
- `pyright /home/claude/Projects/kyle-projects/argus/argus/daemon/server.py /home/claude/Projects/kyle-projects/argus/argus/daemon/systemd_notify.py` (CLI; NOT LSP/editor diagnostics) — expect 0 errors / 0 warnings / 0 informations

**Meta-note on CLI vs LSP pyright** (banked from earlier dispatches): Claude Code's harness-level LSP pyright is more aggressive than CI-run CLI pyright. CLI defaults `reportUnusedParameter=none`; LSP flags additional hints. **CI uses CLI, not LSP** — LSP-only diagnostics are editor convenience, NOT CI failures. Do NOT escalate on LSP-only signals.

The project's `pyproject.toml` has `[tool.pyright] venvPath="." venv=".venv"` configured — CLI pyright resolves `argus.*` + third-party imports (`mcp`, `starlette`, `uvicorn`, `aiosqlite`) via the venv. If you see `Import "X" could not be resolved` from the harness LSP, verify with CLI pyright first; the LSP doesn't see the project config.

Then:

- `git -C /home/claude/Projects/kyle-projects/argus add argus/daemon/server.py argus/daemon/systemd_notify.py`
- `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — expect 2 new files staged

**Git stat semantics note** (banked): for newly-staged files (status `A`), the stat line count is whole-file insertion count, not delta. The cumulative stat will include W1's 4 files + W3's mcp_server.py + W2's 2 files + your 2 files (PM may have committed W1 + W3 by the time you stage; in that case stage shows only your 2 new files). Verify your actual edits landed via grep/inspection; don't rely on stat counts alone.

**DO NOT run pytest.** Strategy 1 inviolable.

---

## 8. Completion STATUS_REPORT format (Hermes → tl-daemon-core)

```
[STATUS_REPORT] W4 (server.py + systemd_notify.py) COMPLETE.
- Sender: <your-agent-id>
- Target: tl-daemon-core

═══ DELIVERABLES (staged, NOT committed) ═══
- argus/daemon/systemd_notify.py: <N> lines
- argus/daemon/server.py: <N> lines

═══ INTERFACE CONFORMANCE ═══
- sd_notify helper: reads NOTIFY_SOCKET; SOCK_DGRAM write; no-op if unset
- server.py wires W1 (get_db) + W2 (ProcessSupervisor) + W3 (create_mcp_server) + uvicorn
- TCP-localhost bind (127.0.0.1); no 0.0.0.0
- Startup sequence: <quote the actual ordering — db init → supervisor init → mcp_server build → uvicorn run → lifespan startup fires sd_notify("READY=1")>
- Shutdown: <describe — typically lifespan teardown fires sd_notify("STOPPING=1") + supervisor.stop() + db close>

═══ DESIGN CHOICES ═══
- Lifespan handler pattern: <Starlette lifespan_context | other>
- CLI args: <argparse args | env-var only | other>
- Configuration: <env-var names + defaults — ARGUS_DATA_DIR, ARGUS_PORT, etc.>
- Module entry: <python -m argus.daemon.server | other>
- Supervisor exposure: <module-level singleton | app.state | other>

═══ PRE-CI VERIFICATION ═══
- ruff check: clean | <error excerpt if not>
- pyright CLI: clean | <error excerpt if not>
- git diff --cached --stat: <files + line counts>

═══ NOTES / CAVEATS ═══
- <any design decisions; surprises; LSP false-positives correctly not-escalated; any sd_notify-outside-systemd edge cases>
- <CR-A item considerations: items 1, 3, 5 verifiable end-to-end after W4 lands>

═══ STAGE STATE ═══
- Staged: <list>
- Modified but NOT staged: <list>
- Untracked: <list>
```

---

## 9. Escalation conditions (Option α — encouraged mid-flight escalation per CEO direction)

CEO's memorialized framing: *"the cleanup worker's escalation discipline (4 options + recommendation when scope-drift hit) is exactly the operational value Option α was supposed to enable."*

STOP work and STATUS_REPORT to `tl-daemon-core` if:

- **Scope drift:** if the integration needs >2 files (e.g., a separate config module turns out cleaner) or if W1/W2/W3 modules expose APIs that don't compose cleanly without a glue layer not anticipated by the brief.
- **Upstream module gap:** if you discover W1/W2/W3 deliverables don't expose what W4 needs (e.g., supervisor doesn't have a "stop()" method but you need one for graceful shutdown). STATUS_REPORT with the specific gap + 2-3 options (call W2 worker back? add helper in W4? change shutdown semantics?).
- **sd_notify timing complexity:** if Starlette lifespan handler doesn't fire at the right moment for sd_notify (e.g., it fires BEFORE the socket bind, not after), STATUS_REPORT with alternative patterns (uvicorn callback? signal-based? worker-thread polling?).
- **Sealed inviolable conflict:** if any §5 item seems wrong in practice.
- **Unexpected CLI pyright errors** beyond the targeted resolution (LSP-only signals are NOT escalation triggers per §7 meta-note).
- **Hermes routing issue:** if you can't reach Hermes from your sidecar (fallback per cleanup-worker pattern: tmux send-keys to `claude:tl-daemon-core`).
- **Any environmental issue** you can't quickly resolve.

When escalating: 2–4 specific options + your recommendation. Don't just describe the problem; propose paths forward. Cleanup-worker dispatch (`comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md`) is the gold-standard template.

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core`.

---

— tl-daemon-core (2026-05-17)
