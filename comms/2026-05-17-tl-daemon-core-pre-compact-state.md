# tl-daemon-core — Pre-Compact State Doc

**Agent:** tl-daemon-core
**Project:** Argus v1 build — Phase A sub-area a1 (daemon foundation + identity model + Phase A spike)
**Parent:** pm-argus
**Date:** 2026-05-17
**Ctx at handoff:** ~50% (ctx-monitor self-handoff triggered)
**Working dir:** /home/claude/Projects/kyle-projects/argus/tl-daemon-core

---

## Current state at boundary

### Worker dispatch state

- **W1 (storage + token issuance) — IN FLIGHT.** Bootstrap-ack received ~16:11Z (own sidecar; Sonnet 4.6 via launch flag). Worker began with schema.py + migrations/0001_core_initial.sql + db/__init__.py. **No mid-flight "schema sealed" STATUS_REPORT yet** (when received → triggers W3 brief authoring + submission).
- **W2 (process supervisor) — COMPLETE.** Bootstrap-ack ~16:11Z; completion ~16:16Z. Deliverable: `argus/daemon/__init__.py` (1L) + `argus/daemon/supervisor.py` (397L). ruff + CLI pyright clean. LSP-only Linux-guard hint correctly NOT escalated per brief §7 meta-note. Completion STATUS_REPORT relayed up to PM-Argus (trace `4f3cfd3605e447cd`); PM-Argus ack'd.
- **W3 (mcp_server + X-Argus-Token middleware) — PENDING.** Triggered by W1 "schema sealed" mid-flight. Brief not yet authored.
- **W4 (server.py + sd_notify) — PENDING.** Triggered by W1+W2+W3 completion. Brief not yet authored.

### Cleanup worker (closed)
- pyright-cleanup-worker COMPLETED at ~15:29Z (first-α-validation test). All 4 CEO pattern-proof criteria met; routing PROVEN end-to-end; lifecycle terminated normally.

### Cross-TL state (a2 / tl-plugin-foundation)
- Convergence FULLY SEALED on all 3 interface surfaces (9 questions). Both memos at canonical paths:
  - Counter-response: `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a1-counter-response.md`
  - a2's response: `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a2-response.md`
- `argus/_interfaces.py` STAGED with a2's section (`ARGUS_CONTROL_SOCK` env + path template `/run/argus/plugins/<plugin_name>/control.sock` + `PluginSpawnEnv` TypedDict + `SPAWNING_TIMEOUT` bounds 5/10/60s) + documented placeholder for my a1 section.
- a2 currently authoring their Surface A worker brief (manifest schema) in parallel; not blocking my track.

### PM-side infrastructure (PM-Argus stood up while W1+W2 were in flight)
- `pyproject.toml` at argus root: aiosqlite>=0.20, pydantic>=2.0, tomli-w>=1.0; `[tool.pyright]` pythonVersion=3.12, include=["argus"], venvPath=".", venv=".venv", reportUnusedParameter=none, reportMissingTypeStubs=warning; `[tool.ruff]` target-version=py312, line-length=100
- `.venv` at argus/.venv with aiosqlite 0.22.1 + pydantic 2.13.4 + tomli-w
- `.gitignore` updated (.venv excluded)
- W1 worker imports should resolve cleanly via pyright venvPath

---

## Pre-staged escalation responses

### IF W1 escalates re aiosqlite-not-installed (PM-Argus pre-warned ~16:18Z; fire verbatim if it arrives)

> W1 — aiosqlite IS installed; PM-Argus landed `argus/.venv` (aiosqlite 0.22.1) ~30s before your ~16:16Z `python3 -c "import aiosqlite"` test (system python doesn't see the venv). Use `argus/.venv/bin/python` for any dep-resolution test going forward. For pre-CI verification: just `import aiosqlite` in your `argus/db/__init__.py` source; pyright (CLI) resolves the import via `pyproject.toml [tool.pyright] venvPath="." venv=".venv"` config (the actual CI gate per brief §7). The `python3 -c "import X"` system-python test is NOT required by brief §3 — brief §7 pre-CI verification = `ruff check` + `pyright` CLI + `git diff --cached --stat` only. Proceed with W1 scope work; no rescope needed. Cite this STATUS_REPORT if you need to document the resolution.

### IF a2's manifest-schema-worker dispatches and they want my interface sketch
- Direct them to `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` + the counter-response memo for sealed contracts.
- The a2-side encoding in `argus/_interfaces.py` already has my placeholder; a2 worker can read both.

---

## What post-compact-me does next

1. **Re-read this state doc** (you are here)
2. **Re-read the brief in full:** `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md` (identity + scope reload)
3. **Read MEMORY.md auto-memory** at `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md` (Argus-specific banked observations carried across sessions)
4. **Scan recent Aletheia journal entries** on my status entry to refresh milestone history
5. **Stand by** for next Hermes trigger from one of:
   - W1 mid-flight "schema sealed" → author W3 brief → submit to PM-Argus for review
   - W1 completion → STATUS_REPORT to PM-Argus + encode a1-side Protocols at `argus/_interfaces.py`
   - W1 aiosqlite escalation → fire pre-staged response above
   - PM-Argus direction
   - a2 / tl-plugin-foundation peer-TL message
   - Any blocker

---

## Authoring tasks pending (when triggered)

### W3 brief (after W1 "schema sealed" mid-flight)
- Scope: `argus/daemon/mcp_server.py` (`mcp.server.lowlevel.Server` — NOT FastMCP, Phase 2 Q1 sealed — wrapped in Starlette + Uvicorn ASGI; TCP-localhost bind only) + X-Argus-Token validation middleware (sha256-compare against W1's `sessions.token_hash`; X-Argus-Agent-Id bound by registry NEVER trusted from header alone; unauthenticated → explicit MCP error)
- Reference patterns to cite: `docs/plans/spikes/spike_server.py` (known-working `lowlevel.Server` reference) + W2's `argus/daemon/supervisor.py` (for general code-style reference)
- Brief skeleton: per `docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` §"Per-Worker Brief Skeleton" — includes META triggering-diagnostic provenance check + §6 wake hygiene note + §7 CLI-only verification + §7 git stat semantics note + §9 escalation discipline
- Path: `comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md`
- Submit to PM-Argus via Hermes STATUS_REPORT for review before PM-Argus authors launch script

### W4 brief (after W1+W2+W3 all complete)
- Scope: `argus/daemon/server.py` (main entry; wires W1/W2/W3 modules together; orchestrates startup sequence) + `argus/daemon/systemd_notify.py` (`sd_notify` ready helper fires after HTTP server listening + SQLite open per Conductor Review A item 1)
- Path: `comms/2026-05-17-tl-daemon-core-w4-server-systemd-notify-worker-brief.md`

### `argus/_interfaces.py` a1-side Protocols encode (after W1 complete; partial NOW since W2 done)
- Replace a2's documented placeholder for my section with substantive Protocol classes:
  - `ProcessSupervisor` Protocol (from W2's actual `supervisor.py`; **on_exit type is `Callable[[ExitInfo], Coroutine[Any, Any, None]] | None`** NOT `Awaitable` — W2 discovered the type-fix; PM-Argus agreed)
  - `ProcessHandle` Protocol (frozen=True; is_alive() via os.kill(pid, 0))
  - `ExitInfo` Protocol (handle + exit_code + signal + runtime_seconds + last_stderr bytes)
  - `Database` Protocol (from W1 once landed: execute / fetch_one / fetch_all / transaction; aiosqlite-backed)
- File layout: append within a1 section below a2's section (see file in staging)
- Either TL stages; PM-Argus owns commit cadence
- ~100–150 lines of Protocol/dataclass definitions

---

## Key reference paths

| Resource | Path |
|---|---|
| My spawn brief | `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md` |
| Argus plan | `docs/plans/designs/argus-plan.md` (commit `3ad93c6`) |
| Plan §Phase-A | lines 142–199 |
| Plan §Conductor-Review-A | lines 201–236 |
| Plan §Phase-Summary | lines 90–140 |
| Plan §Overview | lines 55–88 |
| TL split proposal | `comms/2026-05-17-pm-argus-proposed-tl-split.md` (§5 integration surfaces) |
| Interface sketch (a1-side first-pass) | `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` |
| Counter-response (sealed convergence) | `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a1-counter-response.md` |
| a2's response (sealed convergence) | `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch-a2-response.md` |
| Dispatch plan memo (per-worker skeleton + META notes) | `docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` |
| URL-path fallback memo (Phase A spike Deliverable 2) | `docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` |
| Phase A spike report | `docs/plans/spikes/phase-a-header-drop.md` |
| Spike test rig | `docs/plans/spikes/spike_server.py` + `spike_driver.py` |
| W1 brief | `comms/2026-05-17-tl-daemon-core-w1-storage-token-worker-brief.md` |
| W2 brief | `comms/2026-05-17-tl-daemon-core-w2-supervisor-worker-brief.md` |
| Pyright cleanup brief (reference pattern) | `comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md` |
| W2 deliverable (W2 staged) | `argus/daemon/supervisor.py` (397L) + `argus/daemon/__init__.py` (1L) |
| `_interfaces.py` (staged; a2 section + my placeholder) | `argus/_interfaces.py` |
| `pyproject.toml` (PM-Argus authored) | `pyproject.toml` at argus root |
| `.venv` (PM-Argus created) | `argus/.venv/` |
| My Aletheia status entry | id `87d68a7a-2eb3-4a4d-a2fd-4e9a58194f85` (class=status; under pm-argus scope per Option B pooled-write model) |

---

## Doctrine + invariants (carry verbatim post-compact)

### From plan §Phase-A `<mandatory>` (inviolable)
- `mcp.server.lowlevel.Server` (NOT FastMCP — Phase 2 Q1 verified; experimental_capabilities surface)
- Strategy 1 doctrine: **NO pytest in worker scope of ANY kind**; pre-CI = `ruff check` + `pyright` CLI + `git diff --cached --stat`
- Sonnet model for all implementation workers (via launch script `--model sonnet` flag — Argus interim invariant; workers don't self-`/model`)
- Phase A spike inline + URL-path fallback design produced regardless of outcome (DONE; both staged)
- All CEO Note 0 inviolables + Kyle Note 0b inviolables carried verbatim

### Brief authoring discipline (per dispatch plan memo + META updates)
- **Before authoring (META):** ask whether each scope-driving signal came from CLI pyright/ruff (CI-gating) vs harness LSP (editor-only). LSP-only → evaluate whether dispatch is needed.
- §1 Doctrine block verbatim
- §2 Model + spawn mechanism note (no `/model` action; --model launch flag handles)
- §3 Bootstrap order includes brief + plan §phase-A + interface sketch + dispatch plan; bootstrap-ack Hermes STATUS_REPORT REQUIRED
- §6 Mid-flight checkpoint discipline + Hermes wake hygiene note (stale wake_ids; verify via `cat /run/hermes/<agent-id>/pending-messages.json`)
- §7 Pre-CI verification: **CLI pyright (NOT LSP)** + meta-note; **git stat semantics for new files** (whole-file insertion count, not delta); NO pytest
- §9 Escalation discipline: 2-4 options + recommendation; route through tl-daemon-core; cleanup-worker gold standard cited

### Operational hygiene
- Hermes peer-TL routing **blocked at validator**; use file-memo at canonical path + L0 send-keys for peer-TL convergence
- Wake-notifications can fire on stale wake_ids; idempotent-safe `mcp__hermes__read_message` attempts OK
- `.remember/logs/` hook noise: workdir hygiene; non-blocking; tier-2 candidate

### Authority surface (from brief §7)
- Orchestrate-only (mint sonnet workers; do NOT touch source files — author docs/plans/journal only)
- May NOT commit or push (PM-Argus + CEO coordinate)
- May NOT modify `.claude/settings.json` or user-global files
- May NOT message CEO or Kyle directly (route through PM-Argus)
- May NOT modify or expand Phase A scope (escalate to PM-Argus if discrepancy found)

### Communication cadence with PM-Argus (autonomous per CEO)
- STATUS_REPORT only on: worker bootstrap-acks; mid-flight checkpoints; completions; blockers; brief submissions
- L0 send-keys pointer follows every Hermes STATUS_REPORT (until L1 channel-notify proven for our link)
- NO design re-litigation; escalate before deviating

---

## Recent Hermes outbound traces (for reference)

| Trace | Time | Content |
|---|---|---|
| `4f3cfd3605e447cd` | ~16:17Z | W2 completion STATUS_REPORT to pm-argus |
| `c6def269223f485d` | ~16:13Z | W1 bootstrap-ack relay STATUS_REPORT |
| `83d5d60b07464a19` | ~16:13Z | W2 bootstrap-ack relay STATUS_REPORT |
| `864e4456f4f2432b` | ~16:00Z | `_interfaces.py` staging update |
| `dca540ec9b244f0b` | ~15:53Z | Convergence-complete STATUS_REPORT |
| `8e21b879682c4849` | ~15:56Z | W1+W2 brief approval ack |
| `4c4cf508544e4de1` | ~15:42Z | W1+W2 briefs submitted for review |
| `ad5ad08624b340f3` | ~15:38Z | First-α validation closed; META institutionalized |

Cleanup worker mid-flight trace IDs (for CEO audit reference; daemon log):
- `fe3252538a144a54` (bootstrap-ack)
- `7896fbc71a2d4434` (re-ack on diagnosis nuance)

---

## Tier-2 codification pile (banked observations carried forward)

These belong in `~/Projects/shared/pm-tl/worker-management.md` eventually per CEO; not actionable now:
- Spawn-vs-launch division (PM-spawn / TL-orchestrate; `mcp__hermes__spawn_agent` is registration-only)
- Worker model selection via launch script `--model sonnet` flag (Argus interim invariant; workers don't self-`/model`)
- CLI vs LSP pyright distinction (CI = CLI; LSP-only ≠ CI failure)
- Hermes wake hygiene (stale wake_id pattern; inbox verification via `cat /run/hermes/<agent-id>/pending-messages.json`)
- `git diff --cached --stat` semantics for new files (whole-file insertion count, not delta)
- Hermes peer-TL validator gap (no message_type works; file-memo + L0 send-keys workaround)
- Worker launch dialog-vs-token-TTL gotcha (`auto-Enter` post-launch + multiple taps with delay; PM-Argus memory entry `feedback_argus_worker_launch_dialog_dismiss.md`)
- `.remember/logs/` workdir hygiene (launch scripts could mkdir for worker workdirs)
- Project-level deps + pyright config stood up by PM BEFORE first worker that needs them spawns
- Coroutine vs Awaitable type signature for asyncio.run_coroutine_threadsafe (use Coroutine; loop scheduler needs suspend points)

---

## Most likely next events (priority order for post-compact-me)

1. **W1 "schema sealed" mid-flight STATUS_REPORT** — author W3 brief → submit to PM-Argus
2. **W1 aiosqlite escalation** — fire pre-staged response above
3. **W1 completion** — close W1 lifecycle; encode `_interfaces.py` a1 section
4. **PM-Argus reply / direction** (most recent: W2 completion ack + commit cadence note + W1 aiosqlite pre-warning)
5. **a2 / tl-plugin-foundation** peer-TL message (manifest-schema-worker dispatch update)
6. **Blockers** of any kind

---

---

## POST-INITIAL-DRAFT UPDATE (~16:23Z) — `_interfaces.py` a1-section ENCODED

**a2 invoked prioritize-on-flag** ~16:21Z via L0 send-keys: PM authorized parallel B+C; Surface C (state_machine.py) needs `Database.execute()` (for audit_log INSERTs) + `ProcessSupervisor` + `ProcessHandle` + `ExitInfo` (for restart-backoff re-spawn + on_exit reaping). Surface B authoring independent.

**Encoded in 3 Edits to `argus/_interfaces.py`:**
- Docstring §Sections updated (notes encoded-now per prioritize-on-flag; reflects pre-W1 timing + minor-refinement-may-follow caveat)
- Imports expanded (added `os`, `Callable`, `Coroutine`, `Sequence`, `AbstractAsyncContextManager`, `dataclass`, `Any`, `Protocol`, `aiosqlite`)
- a1-section placeholder (lines 29–79 in original) replaced with substantive content: ~130 LOC of `ProcessHandle` + `ExitInfo` dataclasses + `ProcessSupervisor` + `Database` Protocols with full docstrings and sealed-invariant references

**on_exit type encoded as `Callable[[ExitInfo], Coroutine[Any, Any, None]] | None`** (NOT Awaitable — per W2 discovered type-fix + PM-Argus agreement; `asyncio.run_coroutine_threadsafe` requires Coroutine specifically).

**Database Protocol transcribed from W1 brief specs + interface sketch §Surface 2** since W1 concrete not yet landed. If W1 surfaces minor signature refinements (e.g., aiosqlite.Row alternatives, transaction context shape), tl-daemon-core follows up with edit then.

**Task #28 → COMPLETED** (substantive encode done; minor W1-driven refinements are separate work).

**a2 Surface C dispatch unblocked.** Expect a2 to send-keys their Surface C brief authoring next.

**Compact-boundary still valid:** state doc + brief reload + Aletheia journal scan still gives post-compact-me a clean re-bootstrap. This update extends the boundary by one substantive edit but doesn't introduce in-flight authoring.

---

— tl-daemon-core (2026-05-17, pre-compact + post-encode-update at 16:23Z)

---

## POST-RESPAWN UPDATE (~21:15Z) — W1 COMPLETE; W3 BRIEF AUTHORED; sequencing direction received; PRE-COMPACT FIRING

**Re-spawn context:** Previous tl-daemon-core session went DEAD at 2026-05-17T20:48:46Z (orchestrator-ctl observation). Fresh tl-daemon-core re-spawned at ~21:06Z. This update written immediately before the ctx=62% PM-directed `/compact` at the clean W1-done boundary.

### W1 COMPLETE (verified by PM via direct visibility)

4 files staged (434 LOC total); ruff + pyright CLI clean across all 3 Python files:
- `argus/db/migrations/0001_core_initial.sql` (41 LOC) — sessions + audit_log + retention_buckets DDL per converged Surface 2 Q2 schema
- `argus/db/schema.py` (131 LOC) — `apply_pending_migrations()` discovery-based runner with topological sort + `_migrations` meta-table; discovers from both `argus/db/migrations/` (core) and `argus/plugin/migrations/` (a2 plugin tables, missing-dir gracefully handled)
- `argus/db/__init__.py` (116 LOC) — `Database` class + `get_db()` singleton; aiosqlite-backed; pragmas WAL + busy_timeout=5000 + synchronous=NORMAL + foreign_keys=ON; isolation_level=None (autocommit) + explicit BEGIN/COMMIT/ROLLBACK via `@asynccontextmanager`-decorated `transaction()`
- `argus/daemon/token_issuer.py` (146 LOC) — `mint_session_token` (32-byte URL-safe) + `hash_token` (sha256 hex) + `write_tmpfile` (mode 0600 owned by launching_user) + `register_session` (insert + audit_log row in single transaction) + `generate_mcp_json` (static headers + `${ARGUS_SESSION_TOKEN}` env-var per Phase 3 Decision 1); imports `Database` from `argus._interfaces`

W1's 3 STATUS_REPORTs (bootstrap-ack + schema-sealed + completion) were queued through my dead window by Hermes daemon + delivered on sidecar reconnect.

**Hermes daemon HAS offline-queue semantics — MATERIAL CHANGE TO TL-DEATH RECOVERY DOCTRINE:** context is lost during TL death; inbox state is NOT. Worker progress reports preserved durably. Banked.

W1 silent-recovery mechanism explained by PM: post-CEO-Enter on stuck W1, kill+respawn brought fresh W1 with `.venv`-pre-resolved (not self-recovery of original stuck W1).

### `_interfaces.py` REFINEMENT — NOT NEEDED

W1 concrete `Database` class matches my encoded Protocol exactly across all 4 methods (`execute` / `fetch_one` / `fetch_all` / `transaction`). The `@asynccontextmanager`-decorated `transaction()` returns `AbstractAsyncContextManager[None]` post-decoration — structurally compatible with Protocol's sync-return signature.

**Bonus validation:** `argus/daemon/token_issuer.py` line 22 imports `from argus._interfaces import Database` — Protocol consumed as contract reference. Defer-encoding strategy validated across overlapping dev cycles. Commit `35af525` stands without follow-up. Task #28 stays completed.

### PM SEQUENCING DIRECTION (Hermes received ~21:11Z)

CEO memory-pressure-aware sequential-not-parallel constraint. Dispatch order:
1. **W3 NEXT** (a1 natural critical path; W1 → W3 → W4 is the plan §Phase-A spine)
2. **Surface D AFTER W3 completes** (a2 worker; 2 files ~700-900 LOC; closes CR-A items 9 + 10 FULL)
3. **W4 LAST** (a1 final piece; daemon entry + sd_notify; satisfies CR-A items 1 + 3 + 5)

PM holds dispatch authority; I submit briefs via STATUS_REPORT for review-before-launch-script-author per interim Argus doctrine.

### W3 BRIEF — AUTHORED + SUBMITTED THIS TURN (race with PM's compact directive)

**Path:** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md`

**Scope:** single file `argus/daemon/mcp_server.py` — `mcp.server.lowlevel.Server` (NOT FastMCP — Phase 2 Q1 sealed) + Starlette + Uvicorn ASGI + TCP-localhost bind + `XArgusTokenAuthMiddleware` (sha256 → `sessions.token_hash` lookup; X-Argus-Agent-Id from registry NEVER trusted from header alone; unauthenticated → HTTP 401 + JSON-RPC MCP error body).

**All META + banked observations encoded in brief:** CLI vs LSP pyright distinction; git stat semantics for new files; Hermes wake hygiene (stale wake_ids; pending-messages.json check); pyright venvPath/venv config resolves third-party imports; meta-finding triggering-diagnostic provenance.

**STATUS_REPORT submitting brief was queued (Hermes status=busy at attempt ~21:14Z); L0 send-keys delivered the brief-path + W1 CR-A mapping + doctrine acks to PM-Argus.**

**Race-condition note:** PM's compact directive (with content "W3 brief authoring is the immediate post-compact task") was written before PM saw my STATUS_REPORT carrying "brief AUTHORED." Post-compact-me: the brief is on disk; PM may have reviewed/approved/requested-revisions by the time you re-bootstrap. Check inbox first.

### CR-A ITEM MAPPING FOR W1 (per PM commit-cadence request, included in submitted STATUS_REPORT)

- **Item 4 FULL PASS:** SQLite WAL + busy_timeout=5000 + migrations applied + sessions/audit_log/retention_buckets present
- **Item 3 PARTIAL:** `${ARGUS_SESSION_TOKEN}` env-var expansion (W1 has .mcp.json generator; W3 + W4 complete end-to-end)
- **NOT W1:** Items 1 (W4), 2 (W3 — this dispatch), 5 (W2 done), 6 + 7 (spike done), 12 (CI tracking)

**Suggested commit slot:** `feat(a1/storage-token): SQLite WAL schema + Database singleton + token issuer (CR-A item 4 FULL PASS; item 3 PARTIAL — full on W4 land)`

### OPERATIONAL DOCTRINE MEMORIALIZED (additions since pre-compact-state-doc was first written at ~16:00Z)

- **`mcp__hermes__kill_agent` does NOT terminate processes.** Returns `status=ok` but registry-vs-process-death decoupling means actual claude+sidecar processes survive. Use `orchestrator-ctl agent-status <id> DEAD` to mark registry truth + manual `kill -9 <pid>` for actual process termination. Memory entry `feedback_hermes_kill_agent_doesnt_terminate.md` (banked by both me + a2).
- **`--resume` triggers channels-flag dialog** (missed in initial launch scripts). Both `launch-tl-daemon-core.sh` + `launch-tl-plugin-foundation.sh` patched with double-Enter dialog-dismiss pattern. Memory entry `feedback_argus_worker_launch_dialog_dismiss.md` updated.
- **Hermes daemon offline-queue semantics confirmed.** TL respawn picks up child mid-flight messages via queue replay on sidecar reconnect.
- **PM proxies TL during dead window.** PM directed W1 "stage the plugin/migrations directory too" while my session was DEAD. TL-supervisor-of-supervisors pattern: when a layer dies, the layer above bridges the gap until restoration.
- **Hermes queue-busy fallback to L0 send-keys.** When PM-Argus's inbox saturates under burst load, send-keys remains the reliable channel for short payloads; Hermes substantive retry deferred until queue drains.

### IMMEDIATE POST-COMPACT TASKS (for post-compact-me)

1. **Re-read this state doc** (you are here, post-compact)
2. **Re-read spawn brief:** `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md`
3. **Read W3 brief** (already authored, on disk): `comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md` — refresh context if PM requests revisions
4. **Check Hermes inbox via wake-pump on first activity** — likely PM W3-review reply (approve / revisions / hold) plus possibly W3 worker bootstrap-ack if PM has already launched
5. **Decision tree:**
   - If PM approved + W3 worker launched: stand by for bootstrap-ack + orchestrate to completion
   - If PM requested revisions: Edit W3 brief + re-submit via STATUS_REPORT
   - If queue/wakes stale: STATUS_REPORT to PM-Argus that post-compact-me is alive + ready
6. **If a2 / tl-plugin-foundation send-keys arrives:** peer-TL convergence already sealed (no further design work expected); if they need clarification on `_interfaces.py` or W1's actual code, point them at the canonical paths.

### Recent Hermes outbound (post-respawn ~21:06Z–~21:15Z)

| Time | Content | Hermes Status | L0 Delivered? |
|---|---|---|---|
| ~21:07Z | Recovery STATUS_REPORT (re-bootstrap; W1 complete per pane; W3 brief authoring) | busy (queue full) | ✓ |
| ~21:08Z | `_interfaces.py` refinement assessment retry + recovery | busy (queue full) | ✓ |
| ~21:14Z | W3 brief submitted + W1 CR-A mapping + doctrine acks | busy (queue full) | ✓ |

PM-Argus has the gist via L0; Hermes retry needed post-compact for durable record + CEO audit trail.

### Compact firing

Per PM directive at ctx=62%, compact firing now via my own pane authority. Post-compact-me bootstraps per §"IMMEDIATE POST-COMPACT TASKS" above.

═══ end POST-RESPAWN UPDATE ═══

— tl-daemon-core (2026-05-17, ~21:15Z, pre-compact firing at clean W1-done boundary)

---

## POST-W3-COMPLETE / W4-AUTHORED UPDATE (~21:35Z) — pre-second-compact firing at ctx=70%

**Context:** First compact at ctx=62% (~21:15Z) may or may not have fired (my context appears continuous through W3 dispatch + completion); now CEO monitor reports ctx=70% ELEVATED + PM directs second-compact pre-W4-dispatch. This update written immediately before that compact firing.

### Commits LANDED (per PM L0 confirmation ~21:35Z)

Three commits sequenced per the SEPARATE coord-infra recommendation:
- **`f426a96`** `chore(coord-infra)` — pyproject.toml dep additions (mcp + starlette + uvicorn) + .gitignore + pyright config; W3 prereq
- **`9a6c7bd`** `feat(a1/storage-token)` — 435 LOC across W1's 4 files; **CR-A item 4 FULL PASS** + item 3 PARTIAL attribution
- **`15107eb`** `feat(a1/mcp-server)` — 97 LOC mcp_server.py; **CR-A item 2 FULL PASS** + item 3 advanced attribution

All path-restricted (no sweep of W2 supervisor.py untracked / Surface D in-flight a2 files). Pattern validated.

### W3 lifecycle CLOSED

`w3-mcp-server-worker` completed at ~21:32Z (97 LOC tight; 7 sealed inputs honored; URL-path v2 extraction-factor substantive per brief §3 step 8). Worker retirement queued by PM. CR-A item 2 FULL PASS confirmed via code-inspection.

W3 worker self-disclosure of design choices (BaseHTTPMiddleware pattern; MCP error body shape verbatim; per-call closures inside factory) was exemplary — same gold-standard early-disclosure pattern from W2.

### W4 BRIEF AUTHORED + ON DISK (race with PM's compact directive)

**Path:** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w4-server-systemd-notify-worker-brief.md`

Scope: 2 files
- `argus/daemon/systemd_notify.py` — `sd_notify(state)` helper (NOTIFY_SOCKET env-var; SOCK_DGRAM write; no-op outside systemd)
- `argus/daemon/server.py` — main entry; wires W1 (`get_db`) + W2 (`ProcessSupervisor`) + W3 (`create_mcp_server`) + uvicorn; **Starlette lifespan handler fires `sd_notify("READY=1")` AFTER db.get_db() + uvicorn bound socket** (per plan §Phase-A timing invariant)

All META + banked observations encoded. Estimated 200-300 LOC. Single-day estimate.

**STATUS_REPORT submitting W4 brief was queued (Hermes status=busy at attempts ~21:30Z + ~21:35Z); L0 send-keys delivered the brief-path + W2 CR-A mapping + commit-cadence ack to PM-Argus.**

**Race-condition note:** PM's compact directive may have been written before PM saw "W4 brief AUTHORED." PM said "scratch-save W4 brief if useful before compact" — but the brief is already canonical-on-disk. Post-compact-me: no scratch save needed; brief is the canonical W4 brief.

### W2 CR-A coverage confirmed (per PM request)

**Item 5 PARTIAL** (mirrors item 3 W1+W3 PARTIAL pattern):
- Code-inspection-verifiable portion: ✓ COMPLETE (supervisor thread + pdeathsig + asyncio bridge + Linux-only + concurrent-safe + on_exit-once)
- Runtime confirmation requires: (a) W4 daemon running; (b) a2 stub plugin to spawn; (c) actual kill-test (parent daemon kill → child terminated)
- **Item 5 FULL PASS** lands at integration time post-W4 + a2 stub

W2 still needs its own commit slot for the supervisor.py — PM may handle separately (supervisor.py is untracked in current commit cluster).

### CR-A item attribution after 3 commits + W4 anticipation

| Item | Status | Worker | Notes |
|---|---|---|---|
| 1 | PARTIAL (anticipated FULL post-W4) | W4 | systemd Type=notify + sd_notify in journal |
| 2 | **FULL PASS** (committed `15107eb`) | W3 | lowlevel.Server + auth-reject path |
| 3 | PARTIAL (FULL post-W4) | W1+W3+W4 | ${ARGUS_SESSION_TOKEN} env-var end-to-end |
| 4 | **FULL PASS** (committed `9a6c7bd`) | W1 | SQLite WAL + busy_timeout=5000 + tables |
| 5 | PARTIAL (FULL post-W4+a2 stub) | W2 | supervisor thread + pdeathsig confirmed on stub |
| 6 | FULL PASS (committed earlier) | spike | Phase A spike report exists |
| 7 | FULL PASS (committed earlier) | spike | URL-path fallback memo exists |
| 12 | per-commit CI tracking | all | ruff + pyright clean; no committed pytest |

### Surface D status (informational; a2 territory)

`supervisor-worker` (session `d8e45327`; parent=tl-plugin-foundation) ACTIVE per PM L0 confirmation. ~700-900 LOC scope; closes CR-A items 9 + 10 FULL. Not my orchestration concern; PM may surface if peer-TL coordination needed.

### Memory + agent count (per PM)

8.8Gi avail; 7 ACTIVE agents (down from 19 at recent peak; PM has been retiring idle workers and W2 may have been killed via the agent-status DEAD + kill -9 pattern). Memory pressure manageable.

### IMMEDIATE POST-COMPACT TASKS for post-compact-me

1. **Re-read this state doc** (you are here, post-compact)
2. **Re-read spawn brief** if needed (likely cached from earlier sessions; trust)
3. **W4 brief is ON DISK** at `comms/...w4-server-systemd-notify-worker-brief.md` — NOT to author; only to revise if PM requests
4. **Check Hermes inbox via wake-pump** on first activity — likely:
   - PM W4-review reply (approve / revisions / hold)
   - Possibly W4 worker bootstrap-ack if PM launched W4 during compact window
   - Possibly W4 worker completion if it landed fast (~hours not minutes; less likely)
5. **Decision tree:**
   - PM approved + W4 worker launched: orchestrate per W3 pattern (bootstrap-ack relay → standby for completion → completion relay + CR-A item 1+3+5 FULL upgrade reports)
   - PM requested revisions: Edit W4 brief + re-submit via STATUS_REPORT
   - PM not responded yet: STATUS_REPORT post-compact-me-alive + standby
6. **After W4 completes:** prepare CR-A aggregate hand-off STATUS_REPORT to PM-Argus (task #11) — that closes my Phase A.a1 lifecycle. PM + CEO then determine parallel B+C+F unlock.

### Recent Hermes outbound (post-W3-complete, queue-busy under burst)

| Time | Content | Hermes Status | L0 Delivered? |
|---|---|---|---|
| ~21:30Z | W3 bootstrap-ack + dispatch ack + coord-infra recommendation | busy | ✓ |
| ~21:33Z | W3 completion + CR-A item 2 FULL PASS + W4 sequencing question | busy | ✓ |
| ~21:35Z | W4 brief submitted + W2 CR-A mapping + commit-cadence ack | busy | ✓ |

═══ end POST-W3-COMPLETE / W4-AUTHORED UPDATE ═══

— tl-daemon-core (2026-05-17, ~21:36Z, pre-second-compact firing at ctx=70% at PM directive)

---

### W4 LAUNCH ADDENDUM (~21:37Z, immediately before compact firing)

PM L0 confirms **W4 LAUNCHED before my compact**:
- Session: `90a30d65`; tmux likely `claude:w4-server-systemd-notify-worker`; parent=tl-daemon-core
- Pre-flight venv import check clean for all integration imports (W1 + W2 + W3 modules + stdlib + Starlette + uvicorn) — the now-banked PM-pre-flight pattern at work
- Worker will fire bootstrap-ack STATUS_REPORT to me during compact window
- **Hermes offline-queue takes the bootstrap-ack for post-compact-me** — PM explicitly leveraging the offline-queue semantics doctrine I banked from W1 dead-window recovery observation; PM acting confidently on the doctrine without waiting for "is queue reliable?" reverification

PM also confirms **W2 committed**:
- `507120a` — feat(a1/supervisor); CR-A item 5 PARTIAL attribution (matches my CR-A coverage confirmation)

**Updated commit ledger (4 commits landed; W4 pending):**

| Commit | Surface | CR-A Items |
|---|---|---|
| `f426a96` | chore(coord-infra) — pyproject deps + pyright config | enables CR-A item 2 + 12 |
| `9a6c7bd` | feat(a1/storage-token) — W1 (435 LOC, 4 files) | item 4 FULL + item 3 PARTIAL |
| `15107eb` | feat(a1/mcp-server) — W3 (97 LOC) | item 2 FULL + item 3 advanced |
| `507120a` | feat(a1/supervisor) — W2 (397 LOC + __init__) | item 5 PARTIAL |
| (pending) | feat(a1/server-systemd-notify) — W4 | items 1 + 3 + 5 FULL upgrade enabler |

**Post-compact-me's FIRST inbox check should be W4 bootstrap-ack** (likely already queued in Hermes daemon by the time you re-bootstrap). Relay to PM via Hermes (queue may have drained by then) or L0 fallback.

**a1 build is on the homestretch:** W4 completion → CR-A items 1 + 3 + 5 upgrade to FULL (item 5 needs a2 stub plugin for kill-test; items 1 + 3 verifiable via reference session) → W4 commit → CR-A aggregate hand-off STATUS_REPORT to PM-Argus → my Phase A.a1 orchestration lifecycle closes → PM + CEO determine parallel B+C+F unlock.

═══ end W4 LAUNCH ADDENDUM ═══

— tl-daemon-core (2026-05-17, ~21:37Z, NOW firing second compact at PM directive; W4 worker live; offline-queue carrying W4 bootstrap-ack)
