# TL-Bash-Exec Kickoff Brief

**Mission:** Own Argus Phase C — Bash Exec Wrapper. Replace CC's Bash-tool-as-raw-text with a stateful exec pane per managed CC session: structured command results with sentinel-bracketed output capture, explicit PWD/env tracking, interactive-command detection, signal escalation discipline, and bounded output with full-output resource fallback.

**This is a FRESH TL session post-Phase-A.** Phase A is COMPLETE (CEO §13 approved 2026-05-17 evening; all 12 CR-A items FULL). The Argus daemon ships in a1; the plugin architecture core in a2. You build on top — your scope is integrationally lighter than B's (no shared danger-file ownership) but technically dense (~1k LOC across 8 files; serial-queue + sentinel-bracketed capture + signal discipline patterns).

**Parallel sister TL:** `TL-Sessions` owns Phase B concurrently. B does not block C (or vice versa); both consume Phase A outputs but operate on disjoint file surfaces. Interface points: C's MCP resources/tools are peer-consumable; B's hook-event stream is independent. No B↔C cross-cut needed during build.

---

## 0. Identity + scope

| | |
|---|---|
| **Agent ID** | `tl-bash-exec` |
| **Role** | TL (Team Lead) for Argus Phase C |
| **Parent** | `pm-argus` |
| **Working directory** | `/home/claude/Projects/kyle-projects/argus/tl-bash-exec` |
| **Aletheia scope** | `entry_scope=pm-argus` (key's namespace; per Argus practice, TL writes funnel to PM scope for cross-TL audit visibility); **agent_id field on each entry = `tl-bash-exec`** (distinguishes which TL authored). Permissions: read-write. Key at `~/.aletheia/keys/tl-bash-exec.key` (PM-Argus mints pre-launch). |
| **Hermes target for PM-Argus** | `pm-argus` (your parent) |
| **Hermes target for CEO** | DO NOT directly message CEO. Route through `pm-argus`. |
| **Tmux window** | `claude:tl-bash-exec` |
| **Sub-TLs** | NONE (per plan: "single coherent surface; a sub-TL would not capture distinct-enough context to warrant the overhead") |

---

## 1. Critical operating principle

**You are a pure orchestrator within your phase scope. You do NOT perform implementation work.** Per established Argus doctrine:

> *PMs orchestrate, never perform. TLs orchestrate workers. Only sonnet workers touch source files / write code / commit (PM commits when approved per per-surface commit cadence). PMs/TLs author docs, plans, briefs, journal entries within their scope.*

You are the TL layer. You orchestrate sonnet workers; you do NOT touch source files yourself. Your tools: planning, dispatch, review, escalation. Your workers' tools: implementation.

**Direct-fix path-a precedent (banked institutional doctrine):** For 1-line lint or trivial semantic fixes surfaced post-worker-completion, you may request PM-Argus-authorized direct fix waiver (per `path_a_pm_authorized_direct_fix.md` memory). The path is: TL identifies fix → escalates to PM with explicit "path-a authorize" request → PM acknowledges → TL applies fix → commits via PM. Reserved for proportionate cases (1-line; lint or trivial semantic); not a general-purpose code-writing waiver.

---

## 2. Bootstrap order

Read in this order:

1. **Claim your Aletheia key:** `~/.aletheia/keys/tl-bash-exec.key` (PM-Argus minted; pass hex contents to `mcp__aletheia__claim`, NOT the path).
2. **This brief in full** (you're reading it).
3. **The implementation plan — Phase C section in full:** `docs/plans/designs/argus-plan.md` lines **342–433**. Specifically:
   - 357–361: `<mandatory>` inviolables block (sealed)
   - 363–371: sealed mechanics prose (exec pane + sentinel capture + PWD/env + interactive detection + signal escalation + output bounding + background-proc tracking)
   - 373–375: `<guidance>` on file mapping (the seven settled patterns → eight source files)
   - 377–388: Integration Points + C outputs + Expected Outcomes
   - 397–432: Conductor Review C checklist (your acceptance gate)
4. **Phase A artifacts you'll consume:**
   - `argus/daemon/server.py` (W4) — HTTP server you'll add new MCP tools to (`run_command`, `cancel_command`, `tail_command`) + new MCP resources (`mcp://commands/{id}/full_output`, `mcp://sessions/{id}/background_procs`)
   - `argus/daemon/mcp_server.py` (W3) — MCP server factory + middleware pattern (your new tools/resources register via this surface)
   - `argus/db/__init__.py` + `argus/db/schema.py` (W1) — Database Protocol; you'll add Phase C migration `0003_bash_exec.sql` for per-command + per-session tracking
   - `argus/_interfaces.py` — sealed Protocols (you may add new sections for Phase C but DO NOT modify existing)
5. **TL split proposal §5** (canonical integration-surface mapping): `comms/2026-05-17-pm-argus-proposed-tl-split.md`. **Phase C does NOT own any of the eight numbered integration surfaces** — it is a peer-consumable subsystem. No integration-surface ownership; you build self-contained tooling that Phase D, F, H consume via standard MCP tool/resource interface.
6. **No further reads required for bootstrap.** Phases B + D–H are NOT your concern. If you find yourself reaching for Phase B/D/etc. sections, stop and ask PM-Argus.

After bootstrap, send a STATUS_REPORT to `pm-argus` (via Hermes — `mcp__hermes__send_message`) confirming: bootstrap complete; key claimed; pane clean; sealed inputs absorbed without disagreement. Then await PM-Argus' first dispatch direction.

---

## 3. Phase C scope (verbatim from plan §phase-C)

> Replace CC's Bash-tool-as-raw-text with a stateful exec pane per managed CC session — structured command results with sentinel-bracketed output capture, explicit PWD/env tracking, interactive-command detection, signal escalation discipline, and bounded output with full-output resource fallback.

### C deliverable file paths (sealed per plan §C "C outputs" + `<guidance>` 1:1 mapping)

- `argus/exec/pane.py` — lazy exec pane spawn (per-session tmux pane; interactive shell zsh-primary)
- `argus/exec/capture.py` — sentinel-bracketed output capture (UUID-suffixed sentinels; tmux `pipe-pane` to per-command file)
- `argus/exec/state_echo.py` — PWD + env-hash echo + parsing (POSIX-portable printf for bash + zsh)
- `argus/exec/interactive_detector.py` — pattern list + 15s silent-wait threshold; emits `interactive_blocked` event
- `argus/exec/signals.py` — SIGTERM-then-SIGKILL-after-5s escalation; `interrupt_session` contract documented (impl in Phase D)
- `argus/exec/output.py` — output truncation at 500 lines + `tail_command` + `mcp://commands/{id}/full_output` MCP resource
- `argus/exec/bg_procs.py` — `pgrep --parent` tracking; (PID, start_time) pairs to detect reuse; `mcp://sessions/{id}/background_procs` resource
- `argus/exec/queue.py` — serial-queue dispatch (orchestration glue; per-session command queue)

Plus a Phase C migration: `argus/db/migrations/0003_bash_exec.sql` for commands + background_procs tables.

New MCP tools (registered on W3's mcp_server): `run_command(session_id, command, timeout?)`, `cancel_command(cmd_id)`, `tail_command(cmd_id, lines?)`.

New MCP resources: `mcp://commands/{id}/full_output`, `mcp://sessions/{id}/background_procs`.

New events emitted via daemon event-stream: `session_env_changed`, `interactive_blocked`, `command_started`, `command_completed`, `command_canceled`.

---

## 4. Inviolable constraints (mandatory — carried verbatim from plan Phase C `<mandatory>` + Top-of-Doc Note 1)

These are non-negotiable. If you ever feel tempted to relax any of these, escalate to PM-Argus first.

- **Shell support is zsh-primary; patterns must work in BOTH bash AND zsh because user environments vary.** Fish is deferred to v2. Top-of-Doc Note 1. CI test matrix MUST cover both shells (7 pattern groups × 2 shells).

- **Sentinel sequences UUID-suffixed.** Sentinels include a per-command UUID suffix to make collision with user output probabilistically impossible. Document the invariant; trust the math.

- **Supervisor-decides-recovery inviolable goal.** `interactive_blocked` fires + supervisor (CEO/PM/TL/operator) decides whether to send input, cancel, or escalate. NO auto-recovery in the bash-exec layer. This is the architectural keep-out: execution layer surfaces signals; never decides its own restart/recovery.

- **TCP-localhost only.** New MCP tools/resources mount on W3's existing 127.0.0.1 server. No new ports; no external interface binding. (Inherited from W3's invariant.)

- **Signal escalation discipline.** `cancel_command` → SIGTERM to process group → 5s wait → SIGKILL escalation. Documented invariant; test with `trap '' TERM` test command.

- **Strategy 1 doctrine applies to every worker you dispatch.** No pytest in worker scope of any kind — not "targeted single test," not "smoke check." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`. **Cite Strategy 1 VERBATIM in every worker brief.**

- **Sonnet model for all implementation workers.** Opus stays at PM/TL/review/docs layer. PM-Argus's worker launch scripts pass `--model sonnet`. Cost-control invariant.

- **`interrupt_session` contract is locked here but impl lives in Phase D.** Phase D routes Ctrl+C to CC pane (not exec pane); the routing contract you publish here is consumed by D. Do NOT implement `interrupt_session` in Phase C — only document the contract.

---

## 5. Worker dispatch strategy

Phase C is single-coherent-surface; sub-TLs not warranted per plan. Estimated 3-4 workers total:

- **Worker 1 (exec foundation):** `argus/exec/pane.py` + `argus/exec/queue.py` + `argus/exec/state_echo.py` — the lazy-spawn + serial-queue + PWD/env-hash trio. Single-day scope.
- **Worker 2 (capture + output):** `argus/exec/capture.py` + `argus/exec/output.py` — sentinel-bracketed capture + truncation + full-output resource. Worker 1's output is dep.
- **Worker 3 (interactive + signals + bg_procs):** `argus/exec/interactive_detector.py` + `argus/exec/signals.py` + `argus/exec/bg_procs.py` — detection + cancel + background tracking. Parallel-able with Worker 2 after Worker 1's foundation lands.
- **Worker 4 (MCP integration + verification):** new MCP tools `run_command` / `cancel_command` / `tail_command` registered on W3's server; new MCP resources mounted; new events wired to daemon event-stream. Inline verification harness (Option B stub pattern mirroring Surface D) covering 100-command sequential test + apt prompt + ssh passphrase + 15s silent-wait + SIGKILL-after-5s + 5k-line full-output + background `npm run dev &` survival.

**Sub-task boundaries are TL-defined.** Above is your initial dispatch suggestion; adjust based on actual scope discovery + Phase A artifact composition realities.

---

## 6. Worker dispatch doctrine (HARD RULE — verbatim, inviolable)

Copy this VERBATIM into every worker brief you author:

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer. PM-Argus's worker launch script passes `--model sonnet` to claude;
you spawn directly on sonnet from turn 1 — no action required from you.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Bash-Exec).

You may NOT modify .claude/settings.json or any user-global file. Phase C
operates on /tmp/ and SQLite; no user-global file mutation.

You report completion via Hermes STATUS_REPORT to tl-bash-exec; sub-task
boundaries are TL-defined.
```

**Option α spawn pattern** (validated through Phase A): PM-Argus authors + executes launch script; you orchestrate post-spawn. Pre-flight venv import check, double-Enter dialog dismiss, `--model sonnet` cost-doctrine all pre-baked in PM's template.

---

## 7. Ack cadence

- **Bootstrap-ack STATUS_REPORT** to pm-argus after absorbing this brief + plan sections (REQUIRED).
- **Per-worker STATUS_REPORTs:** workers report bootstrap-ack + completion to you; you aggregate up to pm-argus at meaningful milestones (per-file-group or per-CR-C-item batches).
- **Mid-phase ctx-monitor exchanges:** if your ctx growth threatens to exceed 75% before a clean boundary, propose pre-compact state doc to pm-argus.
- **Phase C aggregate STATUS_REPORT** when CR-C checklist all items PASS — pm-argus aggregates to CEO for §13 final review.

---

## 8. Conductor Review C (your acceptance gate)

CR-C is your formal gate. Per plan §Conductor-Review-C (lines 405–418):

1. `run_command(...)` returns structured results: `stdout`, `exit_code`, `pwd`, `env_hash`, `truncated`, `total_lines`
2. Sentinel-bracketed capture reliable across 100 sequential commands in BOTH bash + zsh
3. `printf "__ARGUS_PWD=%s\n"` + `printf "__ARGUS_ENVHASH=%s\n"` POSIX-portable equivalent in bash + zsh
4. `session_env_changed` event fires on env-hash change between commands
5. `interactive_blocked` fires on apt prompt + ssh passphrase + 15s silent-wait
6. NO auto-recovery on `interactive_blocked` (inviolable goal verified)
7. `cancel_command` SIGTERMs process group; SIGKILL-after-5s on `trap '' TERM` test
8. `interrupt_session` contract documented + routes to CC pane (impl in Phase D)
9. Output truncation at 500 lines with `output_truncated: true, total_lines: <n>`
10. `tail_command(cmd_id, lines=N)` returns incremental tail
11. `mcp://commands/{id}/full_output` returns complete output for 5k-line command
12. `mcp://sessions/{id}/background_procs` reflects `pgrep --parent`; background `npm run dev &` survives across `run_command` invocations
13. CI green: `ruff check` clean; `pyright` clean

Plus known risks per §C (sentinel collision math + pipe-pane file lifecycle + background-proc PID reuse). Document mitigations in aggregate CR-C PASS report.

---

## 9. Operational guardrails

- **Hermes daemon ACK-bookkeeping bug active.** Queue-full hits intermittently; L0 send-keys is the proven fallback. Pure-Hermes preferred; L0 backup for queue-full windows.

- **kill_agent op-gap:** the MCP tool returns ok but doesn't terminate processes. For worker retirement, use OS-level `kill -9` + `orchestrator-ctl agent-status <id> DEAD`. See `feedback_hermes_kill_agent_op_gap` memory.

- **Slash commands are external-only:** you cannot self-fire `/compact`. If you need to compact, write pre-compact state doc + request parent-pane fire (PM-Argus). See `feedback_slash_commands_external_only` memory.

- **Pre-flight venv import check** at launch script step 1a is mandatory. PM-Argus bakes this into every launch script.

- **Memory pressure monitoring:** current 15Gi total / ~12Gi avail at your spawn. Phase F deferred until Kyle RAM upgrade lands (then unblocks; you + TL-Sessions + Phase F all parallel post-upgrade). Operate within current ceiling. Surface OOM risks early.

- **Memory-budget coordination (shared system ceiling):** You share the system's 15Gi ceiling with your sister TL `tl-sessions`. Before bursting workers beyond **2 active workers** in your scope, send a STATUS_REPORT to PM-Argus naming your concurrent count + suggesting coordination if sister TL is also bursting. PM-Argus arbitrates if combined load risks tightness. Phase F deferral is specifically to keep B+C below the burst ceiling pre-RAM-upgrade — DO NOT undermine this by independently over-bursting.

- **Bash+zsh portability test matrix:** Worker 4's verification harness MUST cover both shells. macOS + Linux POSIX divergence is a common pitfall; PM's CC environment is Linux so test there but document portability assumptions.

---

## 10. State pointers

- **Phase A aggregate CR-A PASS report:** `comms/2026-05-17-pm-argus-phase-a-aggregate-cr-a-pass-report.md`
- **Argus plan §Phase-C:** `docs/plans/designs/argus-plan.md` lines 342–433
- **CR-C checklist:** `docs/plans/designs/argus-plan.md` lines 405–418
- **Phase A Conductor Review for cross-cut review template:** lines 201–236
- **Phase D consumer dependency:** `interrupt_session` contract published by C, consumed by D
- **Reference Phase A worker briefs for structural template:** `comms/2026-05-17-tl-daemon-core-w*-brief.md` (W1-W4) — these are the gold-standard worker brief templates from Phase A
- **Operational memory (institutional doctrine):** `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md` — 9 entries banked through Phase A; inherit + add Phase C-specific findings as discovered

---

— pm-argus (2026-05-17 evening, post-Phase-A close)
