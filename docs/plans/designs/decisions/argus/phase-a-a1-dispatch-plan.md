# Phase A.a1 Daemon-Build Dispatch Plan (TL-side pre-CEO-direction sketch)

**Author:** tl-daemon-core
**Date:** 2026-05-17
**Status:** DRAFT pre-flight — for activation when CEO direction on spawn-vs-launch lands + a2-side joint interface convergence completes
**Cleared by:** PM-Argus (idle-work option A, while spawn-vs-launch escalation is in flight to CEO)

---

## Purpose

When CEO direction lands on launch infrastructure + a2 TL spawns + joint interface convergence lands (Python type stubs at `argus/_interfaces.py`), I'll need to immediately dispatch the a1 daemon-build worker fleet. This memo pre-builds the dispatch plan so the cycle time from CEO direction → first worker dispatched is bounded only by per-worker brief authoring against the now-finalized launch mechanism, not by re-thinking decomposition.

**Not yet authored:** per-worker briefs (premature pending interface contracts finalization + CEO launch mechanism). This memo is the decomposition + ordering + critical path; the briefs themselves are fill-in-the-blanks against the skeleton below.

---

## a1 Surfaces → Worker Decomposition (4 workers)

The plan §Phase-A `<core>` paragraph for a1 names three surfaces (daemon process; MCP-over-HTTP server; token issuance + storage). The decomposition below splits across **4 sonnet workers**, prioritizing dependency-driven parallelism over per-surface-per-worker uniformity:

| Worker | Files (a1 scope only) | Dispatched at | Depends on |
|---|---|---|---|
| **W1: storage + token issuance** | `argus/db/schema.py` (SQLite WAL + busy_timeout=5000 + initial migration set + registry/audit/retention tables per design D17); `argus/db/__init__.py` (the `Database` class per interface contract); `argus/daemon/token_issuer.py` (≥32-byte mint + sha256-hash to SQLite + plaintext per-session tmpfile mode 0600 + `${ARGUS_SESSION_TOKEN}` env-var handoff into spawned CC's `.mcp.json` `headers`) | Day 1 | a2 schema delivery convention agreed (a2's plugin tables registered via migrations discovery — see Coordination Points) |
| **W2: process supervisor** | `argus/daemon/supervisor.py` (`ProcessSupervisor` class + `ProcessHandle` + `ExitInfo` per interface contract); OS thread; `pdeathsig=SIGKILL` discipline (`PR_SET_PDEATHSIG` via `prctl`); `asyncio.run_coroutine_threadsafe` bridge for `on_exit` delivery | Day 1 (parallel with W1) | none — pure process management within a1 |
| **W3: MCP-over-HTTP + auth middleware** | `argus/daemon/mcp_server.py` (`mcp.server.lowlevel.Server` — NOT FastMCP, Phase 2 Q1 sealed — wrapped in Starlette + Uvicorn ASGI; TCP-localhost bind only); `X-Argus-Token` validation middleware; `X-Argus-Agent-Id` binding to validated token via registry (NEVER trusted from header alone) | Day 2 (after W1 schema sealed; W1 worker reports "schema sealed" mid-flight as the trigger) | W1 (token-hash storage for validation) |
| **W4: daemon entry + systemd integration** | `argus/daemon/server.py` (main entry; wires W1/W2/W3 together; orchestrates startup sequence); `argus/daemon/systemd_notify.py` (`sd_notify` ready-signal helper, fires after HTTP server listening + SQLite open) | Day 3–4 (after W1/W2/W3 land + their interfaces type-check cleanly) | W1, W2, W3 all importable + interface-conformant |

### Rationale for the 4-way split

- **W1 + W2 truly parallel.** Pure data-store work vs pure process-management work; zero shared invariants between them; different daily-work textures (SQLite schema design + token cryptography vs `prctl` + threading + asyncio interop).
- **W3 starts at "W1 schema sealed", not "W1 complete".** Middleware can be drafted against the schema spec before W1 finishes implementation. Mid-flight Hermes STATUS_REPORT from W1 announcing schema-sealed is the dispatch trigger for W3. This shaves ~1 day of wall-clock.
- **W4 last** because it's the integration point that wires everything together; doesn't make sense to dispatch before W1/W2/W3 modules import cleanly. W4's brief lists its dependencies explicitly + assumes the upstream worker outputs are stable.
- **No worker owns more than 2 files** in the dispatched scope — keeps per-worker brief tight + scope sharp.

### Alternative considered: 5-way split (rejected)

A 5-way split would separate W1 into W1a (`db/schema.py` + `db/__init__.py`) + W1b (`token_issuer.py`). Rejected because the SQLite schema and token storage are tightly coupled: the token issuer needs to know the column shape of the sessions/tokens table; either it imports from W1a (creating a hard dependency that re-sequences the dispatch) or the schema is duplicated. Single-worker ownership of both is cleaner. Sonnet model handles ~400 LOC in one focused dispatch without trouble.

---

## Dispatch Ordering + Critical Path

```
Day 1:  W1 (storage + token) ─────────┐
        W2 (process supervisor) ──────┤
Day 2:                                ├─→ W3 (mcp_server + middleware) ──┐
Day 3:                                                                   │
Day 4:                                                                   └─→ W4 (server.py + sd_notify) ──→ CR-A items 1, 2, 3, 4, 5
```

- **Day 1:** Dispatch W1 + W2 in parallel (immediately after CEO direction + a2 interface convergence). 2–3 worker-days each (sonnet workers tend toward the lower end of estimates).
- **Day 2:** Dispatch W3 once W1 schema is sealed. 2–3 worker-days.
- **Day 3–4:** Dispatch W4 once W1/W2/W3 final STATUS_REPORTs received + I verify imports type-check cleanly. 1–2 worker-days.

**Critical path: W1 → W3 → W4.** W2 runs in parallel and is unlikely to be the long pole (process supervisor is a well-bounded scope).

**Wall-clock estimate:** 4–5 days for a1 build. Matches plan §Phase-Summary's "4–5 days (a1 + a2 sub-parallel)" estimate.

---

## Per-Worker Brief Skeleton

### Before authoring (META: triggering-diagnostic provenance check)

For each diagnostic or scope item driving the worker's task, ask: **did this signal come from CLI `pyright`/`ruff` (CI-gating) OR from Claude Code's harness LSP (editor-only)?** If LSP-only, evaluate whether the dispatch is actually needed. The pyright-cleanup-worker dispatch (2026-05-17) was triggered by an LSP-only diagnostic that CI never flagged; the dispatch served as the first-α-validation test (genuinely valuable for that purpose), but the underlying "bug" was an LSP-vs-CLI discrepancy, not a CI signal. Future briefs should not chase LSP-only hints — they're editor convenience, not work-worthy.

### Skeleton

Each worker brief follows this skeleton (refined from the spike worker brief + pyright cleanup worker brief already authored):

1. **Identity + scope** — Role: sonnet WORKER (achieved via launch script's `--model sonnet` flag; Argus interim doctrine — no in-brief `/model` direction needed since workers spawn directly on sonnet from turn 1). Spawn mechanism: **Option α** (`mcp__hermes__spawn_agent` + PM-Argus-authored + executed launch script per PM-spawn / TL-orchestrate division). Parent: tl-daemon-core. Hermes target: tl-daemon-core.
2. **Doctrine block** — verbatim 4-paragraph Strategy 1 + sonnet + no commits + no `.claude/settings.json` mods + Hermes-report-to-TL block (from PM-Argus brief §8).
3. **Bootstrap order** — Read brief; read plan §Phase-A relevant lines; read `argus/_interfaces.py` for sealed type contracts; read related-worker outputs if any (e.g., W3 reads W1's schema.py output to know the exact table shape it queries against).
4. **Bootstrap-ack mid-flight Hermes STATUS_REPORT** — REQUIRED per Option α doctrine; chain-validation discipline (proven in first-α test).
5. **Scope** — Specific files to author + specific interfaces to implement (per `argus/_interfaces.py` Protocol classes).
6. **Mid-flight checkpoint STATUS_REPORTs** — for multi-day workers, send at major milestones. Specifically:
   - **W1:** "schema sealed" STATUS_REPORT mid-flight (triggers W3 dispatch); then completion STATUS_REPORT.
   - **W2:** completion STATUS_REPORT only (no mid-flight checkpoint required; surface is small + cohesive).
   - **W3:** "middleware drafted, integrating with W1 token validation" mid-flight (signals progress); then completion STATUS_REPORT.
   - **W4:** "imports OK, wiring in progress" mid-flight (signals daemon assembly underway); then completion STATUS_REPORT.

   *Hermes wake hygiene (banked from cleanup-worker dispatch, 2026-05-17):* wake-notifications may re-fire on stale wake_ids — the same wake_id can arrive multiple times for an already-serviced message. Workers should verify actual inbox state via `cat /run/hermes/<your-agent-id>/pending-messages.json` before assuming a new message is genuinely pending; empty `[]` means inbox truly empty regardless of wake count. Don't loop on spurious wake echoes. Worker briefs should include this hygiene note explicitly.
7. **Pre-CI verification — CLI tools only, NOT LSP** — `ruff check` + `pyright` (CLI; NOT Claude Code's harness-level LSP-integrated pyright which is more aggressive than CI) + `git diff --cached --stat`; **NO `pytest`**. Cite Strategy 1 verbatim.

   *Meta-finding from pyright-cleanup-worker dispatch (2026-05-17):* Claude Code's harness-level LSP pyright surfaces hints (e.g., `reportUnusedParameter`, default-`none` in CLI) that the CI-run CLI pyright does NOT flag. CI uses CLI. LSP-only diagnostics are editor convenience, NOT CI failures. Worker briefs MUST instruct workers to escalate only on CLI failures, never on LSP-only signals.

   *`git diff --cached --stat` semantics (banked from cleanup-worker dispatch):* for newly-staged files (status-`A`), the stat line count is the WHOLE-FILE insertion count, not the delta from any prior state. Workers should verify their actual edit landed by grep / inspection of the staged blob, not by reading the stat line count for new files. Worth a callout in completion STATUS_REPORT when relevant ("4 files / 642 insertions" can be misread as "this worker staged 4 files" when only 1 file's edit was the worker's actual contribution).
8. **Completion STATUS_REPORT format** — structured payload covering deliverables, verification results, stage state, design-points-coverage (where relevant).
9. **Escalation conditions** — explicit list; route through tl-daemon-core (NEVER directly to pm-argus, CEO, or Kyle); do not push past silently.

Per-worker variants will fill in: specific files, specific interfaces, specific milestones, specific reference reads, specific design-points relevant to their scope.

---

## Conductor Review A Mapping (my scope: items 1–7 + 12)

| CR-A Item | Verification | Worker that lands it |
|---|---|---|
| 1: systemd `Type=notify` + `sd_notify` observed in journal | `systemctl --user status argus` reports `active (running)` + `journalctl --user -u argus` shows sd_notify | **W4** (systemd_notify + server.py wiring) |
| 2: `mcp.server.lowlevel.Server` (NOT FastMCP); unauthenticated reject path | curl unauthenticated POST → explicit MCP error response | **W3** (mcp_server + middleware) |
| 3: `${ARGUS_SESSION_TOKEN}` env-var expansion end-to-end | Reference session launched with `.mcp.json` headers; validation hits daemon; accepted | **W1 + W3 + W4** (token issuer + middleware + integration) |
| 4: SQLite WAL + busy_timeout=5000 + tables present | `sqlite3 argus.db ".pragma journal_mode" ".pragma busy_timeout" ".tables"` | **W1** (db/schema.py) |
| 5: supervisor thread + pdeathsig=SIGKILL confirmed on stub plugin | Stub plugin sub-process spawned; kill parent daemon → child terminates within ~1s | **W2** (supervisor.py) |
| 6: Spike report at docs/plans/spikes/phase-a-header-drop.md with verdict | already PASS | (Phase A spike — done) |
| 7: URL-path fallback design memo regardless of verdict | already PASS | (Phase A spike — done) |
| 12: CI green (ruff + pyright); no local pytest committed | CI pipeline | all workers (per-file verification) + my own cross-cutting verification cycle pre-handoff |

**Items 8–11 belong to a2** (manifest schema; control-plane RPC round-trip; lifecycle state machine; argus-ctl upgrade/rollback) — explicitly NOT my chase.

---

## Coordination Points

### With a2 (TL-Plugin-Architecture/Plugin-Foundation, not yet spawned)

- **`argus/_interfaces.py` Protocol classes** — joint convergence product. Both TLs encode finalized contracts here pre-worker-dispatch; workers reference these instead of the draft interface sketch memo.
- **Schema migrations directory convention** — a2 delivers its plugin tables via `argus/plugin/migrations/`; a1's W1 worker brief includes the migrator discovery code that finds both a1 and a2 migrations at daemon startup. Schema-ordering: a1 core tables first (sessions, audit_log, retention_buckets); a2 plugin tables second (depend on the foreign-key targets in core if any).
- **Control-plane socket env-var** — a2 owns the actual ZMQ-UDS socket lifecycle; W2 (supervisor) just passes `env={"ARGUS_CONTROL_SOCK": <a2-supplied path>}` through to spawned children. Coordination point: env-var name (proposed `ARGUS_CONTROL_SOCK` in interface sketch; a2 confirms).

### With PM-Argus (launch mechanism + commit coordination)

- **Launch:** per CEO direction (pending). My role: provide brief pointer + role + agent_id per worker; PM-Argus runs launch per CEO-finalized mechanism. Per-worker workdir convention: `argus/workers/<agent-id>/` (my proposal; PM-Argus may have an existing convention).
- **Commits:** I stage; PM-Argus + CEO coordinate commit cadence. I will NOT commit even after all workers land + verifications pass. The post-Phase-A commit cluster is PM-Argus's call (likely after Conductor Review A aggregate PASS).

### With CEO (gates + standing autonomy)

- **First-α-success gate** (currently held): pyright cleanup worker dispatched via Option α + own-sidecar healthy + mid-flight Hermes STATUS_REPORT delivered + final fix + pre-CI clean. Until landed, NO a1 worker dispatches.
- **a2 spawn gate** (cascaded; unlocks at first-α-success).
- **Conductor Review A aggregate** (gates B+C+F parallel kickoff after Phase A passes): my scope ends at CR-A items 1–7+12 PASS; PM-Argus + CEO combine with a2's items 8–11 for the aggregate pass.

---

## Open Risks

1. **a2 TL spawn delay.** If a2 isn't spawned + converged on `argus/_interfaces.py` by my Day 1, W1 + W2 dispatch against the draft interface sketch (mostly stable for storage + supervisor; less so for plugin schema convention which is a2's domain). **Mitigation:** W1 + W2 (both have minimal a2-dependence) dispatch first; W3 + W4 can wait briefly for joint convergence. If a2 is slow, a1 still makes meaningful progress; W3 + W4 may need slight rework if joint convergence changes contracts.
2. **Schema migration ordering across a1/a2.** Do a2's plugin tables depend on a1's sessions table (foreign keys)? Unlikely (plugins are independent of sessions in the design) but worth confirming at joint sync. **Mitigation:** explicit dependency declarations in migration file headers.
3. **`pdeathsig` portability.** `PR_SET_PDEATHSIG` is Linux-specific. Plan §Phase-A doesn't call out non-Linux support; Argus is Linux-only per inviolable goal entries (zsh-primary, systemd, etc.). W2 worker brief will cite Linux-only requirement explicitly.
4. **`mcp.server.lowlevel.Server` API surface.** W3 worker needs familiarity with the lowlevel API (not FastMCP). Worker brief should reference: (a) the spike's `spike_server.py` as a known-working reference pattern (since the spike successfully built one using this exact API); (b) https://github.com/modelcontextprotocol/python-sdk lowlevel docs.
5. **Single-writer contention on SQLite.** With multiple workers building in parallel (W1 building schema; eventually concurrent reader/writer paths via W3 middleware + W4 daemon writes), there's a risk of WAL checkpoint contention at runtime. `busy_timeout=5000` handles it but W1 worker brief should include a brief stress-pattern note (e.g., long-running write transactions should be avoided in middleware paths).

---

## Activation Sequence (when CEO direction + a2 convergence land)

1. PM-Argus relays CEO's spawn-vs-launch direction → I know the launch mechanism (script call vs PM-handles-launch vs hybrid).
2. Pyright cleanup worker dispatches via that mechanism (first-α-validation test).
3. First-α-success → CEO releases a2 spawn gate → PM-Argus spawns a2 TL.
4. a2 reads my interface sketch memo + responds with first-pass counter-proposal memo.
5. PM-Argus convenes joint sync → final `argus/_interfaces.py` Protocol contracts encoded + committed (sealed from here onward unless both TLs coordinate via PM-Argus to break the seal).
6. I dispatch W1 + W2 in parallel (Day 1).
7. W1 mid-flight "schema sealed" STATUS_REPORT → I dispatch W3 (Day 2).
8. W1 + W2 + W3 final STATUS_REPORTs received + my own pyright cross-import check → I dispatch W4 (Day 3–4).
9. W4 completes → I run my own cross-cutting verification cycle (ruff + pyright across all a1 modules; manual integration sanity check that the daemon starts, sd_notify fires, SQLite opens, MCP server accepts authenticated requests).
10. Per-CR-A-item PASS STATUS_REPORTs to PM-Argus as each verifies.
11. Aggregate CR-A hand-off to PM-Argus.
12. PM-Argus + CEO release parallel B+C+F kickoff.

---

## Notes for future readers

- This memo is the TL-side decomposition + scheduling. The per-worker briefs are filled in at dispatch time once interface contracts are sealed.
- All worker briefs cite Option α + spawn_agent + per-CEO-finalized launch mechanism.
- The Phase A spike worker brief (β / Agent tool) + pyright cleanup worker brief (α / spawn_agent) are reference patterns to crib from — but the a1 daemon-build workers carry more invariants (interface contracts, multi-day scope, mid-flight checkpoint discipline) than either reference brief, so per-worker authoring is non-trivial.
- If CEO's spawn-vs-launch direction lands differently from what's anticipated (e.g., a totally different launch mechanism), this memo's Coordination Points and per-worker brief skeleton step (1) need adjustment, but the decomposition + ordering + critical path remain.

— tl-daemon-core (2026-05-17)
