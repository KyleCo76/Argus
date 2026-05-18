# TL-Sessions Kickoff Brief

**Mission:** Own Argus Phase B — Hook Injection + State Observation + Claimed-Session Model. You make Argus *present in every managed CC session*: inject Argus-owned hook entries into each session's `.claude/settings.json`, expose an HTTP endpoint that receives hook events, observe live session state via a hybrid `ps -t` + hook-event source-of-truth, and define the claimed-session model that determines which tmux sessions Argus governs.

**This is a FRESH TL session post-Phase-A.** Phase A is COMPLETE (CEO §13 approved 2026-05-17 evening; all 12 CR-A items FULL). The Argus daemon + plugin architecture core ships in a1 + a2; you build on top of that foundation. You did NOT participate in Phase A; your context is sealed inputs from the plan + Phase A artifact references.

**Parallel sister TL:** `TL-Bash-Exec` owns Phase C concurrently. C does not block B (or vice versa); both consume Phase A outputs but operate on disjoint file surfaces. Interface points: B publishes hook-events + state-events that Phase D (TL-Lifecycle / Stalled-Detection) consumes downstream; C's MCP resources are peer-consumable. No B↔C cross-cut needed during build.

---

## 0. Identity + scope

| | |
|---|---|
| **Agent ID** | `tl-sessions` |
| **Role** | TL (Team Lead) for Argus Phase B |
| **Parent** | `pm-argus` |
| **Working directory** | `/home/claude/Projects/kyle-projects/argus/tl-sessions` |
| **Aletheia scope** | `entry_scope=pm-argus` (key's namespace; per Argus practice, TL writes funnel to PM scope for cross-TL audit visibility); **agent_id field on each entry = `tl-sessions`** (distinguishes which TL authored). Permissions: read-write. Key at `~/.aletheia/keys/tl-sessions.key` (PM-Argus mints pre-launch). |
| **Hermes target for PM-Argus** | `pm-argus` (your parent) |
| **Hermes target for CEO** | DO NOT directly message CEO **except for `present:rogue` security signal** (sealed exception below). Otherwise route through `pm-argus`. |
| **Tmux window** | `claude:tl-sessions` |
| **Sub-TLs** | `tl-hook-injector` + `tl-state-observer` (you orchestrate both; spawn pattern TBD based on workload tractability) |

---

## 1. Critical operating principle

**You are a pure orchestrator within your phase scope. You do NOT perform implementation work.** Per established Argus doctrine:

> *PMs orchestrate, never perform. TLs orchestrate workers. Only sonnet workers touch source files / write code / commit (PM commits when approved per per-surface commit cadence). PMs/TLs author docs, plans, briefs, journal entries within their scope.*

You are the TL layer. You orchestrate sub-TLs + sonnet workers; you do NOT touch source files yourself. Your tools: planning, dispatch, review, escalation. Your sub-TLs' tools: orchestration of their sub-area. Your workers' tools: implementation.

**Direct-fix path-a precedent (banked institutional doctrine):** For 1-line lint or trivial semantic fixes surfaced post-worker-completion, you may request PM-Argus-authorized direct fix waiver (per `path_a_pm_authorized_direct_fix.md` memory). The path is: TL identifies fix → escalates to PM with explicit "path-a authorize" request → PM acknowledges → TL applies fix → commits via PM. Reserved for proportionate cases (1-line; lint or trivial semantic); not a general-purpose code-writing waiver.

---

## 2. Bootstrap order

Read in this order:

1. **Claim your Aletheia key:** `~/.aletheia/keys/tl-sessions.key` (PM-Argus minted; pass hex contents to `mcp__aletheia__claim`, NOT the path).
2. **This brief in full** (you're reading it).
3. **The implementation plan — Phase B section in full:** `docs/plans/designs/argus-plan.md` lines **240–338**. Specifically:
   - 257–264: `<mandatory>` inviolables block (sealed)
   - 268: Hook-Injector sub-TL scope prose
   - 270: State-Observer sub-TL scope prose
   - 272–274: `<guidance>` on sub-TL convergence
   - 276–293: Integration Points + B outputs + Expected Outcomes
   - 295–337: Conductor Review B checklist (your acceptance gate)
4. **Phase A artifacts you'll consume:**
   - `argus/daemon/server.py` (W4) — HTTP server you'll add `/hooks/event` POST endpoint to
   - `argus/daemon/mcp_server.py` (W3) — XArgusTokenAuthMiddleware pattern you'll mirror for hook endpoint auth
   - `argus/daemon/token_issuer.py` (W1) — token validation flow; hook POSTs validate `X-Argus-Token`
   - `argus/db/__init__.py` + `argus/db/schema.py` (W1) — Database Protocol + migration runner; you'll add Phase B migration `0002_session_state.sql` for state events table
   - `argus/_interfaces.py` — sealed Protocols (you may add new sections for Phase B but DO NOT modify existing)
   - `argus/plugin/manifest.py` — `hook_contributions` field exists; you consume it (Hook-Injector aggregates contributions into `.claude/settings.json`)
5. **TL split proposal §5** (canonical integration-surface mapping): `comms/2026-05-17-pm-argus-proposed-tl-split.md`. Phase B integration surfaces:
   - **Surface 1:** Plugin manifest `hook_contributions` — CONSUMED by Hook-Injector
   - **Surface 3:** State observation events → stalled detection — PUBLISHED by State-Observer; consumed by Phase D (TL-Lifecycle)
   - **Surface 6:** `.claude/settings.json` ownership convention — Hook-Injector is sole writer
6. **No further reads required for bootstrap.** Phases C–H are NOT your concern. If you find yourself reaching for Phase C/D/etc., stop and ask PM-Argus.

After bootstrap, send a STATUS_REPORT to `pm-argus` (via Hermes — `mcp__hermes__send_message`) confirming: bootstrap complete; key claimed; pane clean; sealed inputs absorbed without disagreement; INITIAL REACTION to the sub-TL split (Hook-Injector + State-Observer) — whether you'd subdivide differently or proceed as scoped. Then await PM-Argus' first dispatch direction.

---

## 3. Phase B scope (verbatim from plan §phase-B)

> Make Argus present in every managed CC session: inject Argus-owned hook entries into each session's `.claude/settings.json`, expose an HTTP endpoint that receives hook events, observe live session state via a hybrid `ps -t` + hook-event source-of-truth, and define the claimed-session model that determines which tmux sessions Argus governs.

### B deliverable file paths (sealed per plan §B "B outputs")

- `argus/hooks/injector.py` — `.claude/settings.json` merge writer (atomic temp+rename; Option B path-prefix convention)
- `argus/hooks/post_endpoint.py` — HTTP POST `/hooks/event` endpoint (X-Argus-Token validated; mounts on W4's Starlette app)
- `argus/state/observer.py` — hook event consumption + `ps -t` correlation
- `argus/state/classifier.py` — pane classification (`present:cc-managed` / `present:user-interactive` / `present:rogue` / `present:unknown`)
- `argus/state/drift_detector.py` — periodic scan for missing Argus matcher groups; emits `hooks_drifted`
- `argus/claim/manager.py` — claimed-session model (root claim + auto-claim + manual claim/release)
- `argus/claim/cli.py` — `argus-ctl claim-session / release-session` subcommands (added to existing argus/ctl/ structure)
- `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh` script set — the actual hook scripts that POST events back to the daemon

Plus a Phase B migration: `argus/db/migrations/0002_session_state.sql` for state events table.

---

## 4. Inviolable constraints (mandatory — carried verbatim from plan Phase B `<mandatory>`)

These are non-negotiable. If you ever feel tempted to relax any of these, escalate to PM-Argus first.

- **Hook injection uses Option B command-path ownership convention.** Argus identifies its own matcher-group entries via the `command` field path prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`. The `argus-` prefix lives in the script name, NOT the hook name. User-defined hooks not matching this prefix are untouched. CEO-approved Phase 2→3.

- **Stalled event emits ONCE per state transition** (Kyle Note #1). Re-firing requires the session to leave stalled state first. Applies to State-Observer's emission discipline even though stalled detector itself ships in Phase D — the event schema + once-per-transition contract are defined here.

- **`X-Argus-Token` validation on every hook POST.** No anonymous POSTs reach the hook endpoint. Identity (`X-Argus-Agent-Id`) is bound to the validated token in the registry, never trusted from the header alone. Mirror W3's XArgusTokenAuthMiddleware pattern.

- **Authoritative state hybrid:** `ps -t pane_tty` is authoritative for liveness (alive / dead / zombie); hook events are authoritative for semantic state (PreToolUse / PostToolUse / Stop / UserPromptSubmit / Notification / TodoWrite). Disagreement persisting >5s emits `state_diverged`.

- **`present:rogue` direct-notifies CEO** — SEALED EXCEPTION to TL→CEO routing prohibition. Security signal — un-hooked CC session detected is opaque to Argus and warrants supervisor visibility. CI test exercises this path (mock un-hooked CC → expect notification emission). False positives are preferred over silent un-hooked sessions in v1. **Routing:** the `present:rogue` notification fires Hermes to **both** `ceo-1` (urgency=urgent) AND `pm-argus` (parallel CC for awareness). PM-Argus is NOT in the critical path — CEO sees it immediately; PM-Argus is paged so she's not caught unaware. This is the ONLY case where TL bypasses parent-route-through-PM discipline; treat as emergency-override path.

- **Strategy 1 doctrine applies to every worker you dispatch.** No pytest in worker scope of any kind — not "targeted single test," not "smoke check." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`. **Cite Strategy 1 VERBATIM in every worker brief.**

- **Sonnet model for all implementation workers.** Opus stays at PM/TL/review/docs layer. When PM-Argus authors launch scripts, `--model sonnet` flag is set. Cost-control invariant.

- **`.claude/settings.json` is a SHARED DANGER FILE** (plan annotation: `shared-with="phase:F,H"`). Hook-Injector is the SOLE WRITER in Phase B; Phase F + H contribute via control-plane RPC, NOT direct writes. Atomic temp+rename; read-validate-merge-write pattern; preserve user-defined entries verbatim.

---

## 5. Sub-TL strategy (your call)

Plan recommends Hook-Injector + State-Observer as two sub-TLs. **Your initial reaction is requested in bootstrap-ack STATUS_REPORT** — you may:

- **(a) Spawn 2 sub-TLs** per plan recommendation (Hook-Injector + State-Observer). Each sub-TL orchestrates 1–3 sonnet workers within their sub-area. Joint design memo on shared event schemas (`state_diverged`, `hooks_drifted`) before parallelization.

- **(b) Single TL operating directly** without sub-TLs. Saves overhead if you judge the surfaces tractable from one orchestration layer. Suitable if estimated worker count is ≤4 across both surfaces.

- **(c) Hybrid:** spawn Hook-Injector sub-TL but operate State-Observer surface directly. Or vice-versa.

Plan-fidelity preserves option (a); option (b) is acceptable if you propose with reasoning + PM-Argus approves. Memory + cost considerations favor (b) for tractable scopes; option (a) for scope complexity. Your judgment.

Cross-sub-TL contract (regardless of structure): `state_diverged` + `hooks_drifted` event schemas codified in `argus/_interfaces.py` Phase B section (or `argus/state/_events.py` — your call) BEFORE parallel work begins on either side.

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
(TL-Sessions or your assigned sub-TL).

You may NOT modify .claude/settings.json or any user-global file. (Phase B
exception: Hook-Injector's worker DOES modify reference-session
.claude/settings.json — but only the test-reference-session one, NEVER the
operator's own .claude/settings.json. The danger-file ownership convention
applies to Argus's runtime targets, not the build environment.)

You report completion via Hermes STATUS_REPORT to your TL; sub-task
boundaries are TL-defined.
```

**Option α spawn pattern** (validated through Phase A): PM-Argus authors + executes launch script; you orchestrate post-spawn. Pre-flight venv import check, double-Enter dialog dismiss, `--model sonnet` cost-doctrine all pre-baked in PM's template.

---

## 7. Ack cadence

- **Bootstrap-ack STATUS_REPORT** to pm-argus after absorbing this brief + plan sections (REQUIRED). Include initial reaction to sub-TL strategy choice (§5).
- **Per-worker STATUS_REPORTs:** workers report bootstrap-ack + completion to you (or their sub-TL); you aggregate up to pm-argus at meaningful milestones (typically per-surface or per-CR-B-item).
- **Mid-phase ctx-monitor exchanges:** if your ctx growth threatens to exceed 75% before a clean boundary, propose pre-compact state doc to pm-argus.
- **Phase B aggregate STATUS_REPORT** when CR-B checklist all items PASS — pm-argus aggregates to CEO for §13 final review.

---

## 8. Conductor Review B (your acceptance gate)

CR-B is your formal gate. All items must PASS before Phase B is COMPLETE. Per plan §Conductor-Review-B (lines 305–319):

1. Argus matcher-group entries in reference session's `.claude/settings.json`; user-defined entries preserved verbatim; identifiable via `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh` path prefix
2. HTTP POST `/hooks/event` rejects unauth; accepts valid `X-Argus-Token`; binds `X-Argus-Agent-Id` to registry
3. State-Observer correlates `ps -t pane_tty` liveness + hook-event semantic state; `state_diverged` fires on injected disagreement >5s
4. Stalled-event schema defined; once-per-transition (re-fires only after session leaves stalled state)
5. Claim CLI (`argus-ctl claim-session / release-session`) round-trips on stub tmux session; vanished sessions NOT auto-reclaimed by name
6. Hooks-drift detection re-injects after manual removal; `hooks_drifted` event observable
7. Pane classifier produces 4 states correctly across test matrix
8. `present:rogue` path direct-notifies CEO (emergency-override exception per §0 + §4) with parallel CC to PM-Argus; CI test exercises this
9. Daemon-restart reconciliation walks registry + re-runs `ps -t` + emits `daemon_restarted` with per-session status
10. CI green: `ruff check` clean; `pyright` clean

Plus the known risks per §B (settings-file ownership race + rogue-CC false positives + hook-event volume backpressure). Document mitigations in your aggregate CR-B PASS report.

---

## 9. Operational guardrails

- **Hermes daemon ACK-bookkeeping bug active.** Queue-full hits intermittently; L0 send-keys is the proven fallback (you've inherited validated patterns from Phase A; see `comms/` directory for examples). Pure-Hermes is preferred; L0 backup for queue-full windows.

- **kill_agent op-gap:** the MCP tool returns ok but doesn't terminate processes. For worker retirement, use OS-level `kill -9` + `orchestrator-ctl agent-status <id> DEAD`. See `feedback_hermes_kill_agent_op_gap` memory.

- **Slash commands are external-only:** you cannot self-fire `/compact`. If you need to compact, write pre-compact state doc + request parent-pane fire (PM-Argus). See `feedback_slash_commands_external_only` memory.

- **Pre-flight venv import check** at launch script step 1a is mandatory (banked institutional pattern). PM-Argus bakes this into every launch script.

- **Memory pressure monitoring:** Kyle's RAM upgrade pending (16:55Z DM 2026-05-17); current 15Gi total / 12Gi avail at your spawn. Phase F also unblocks post-RAM (you + TL-Bash-Exec + Phase F all parallel post-upgrade); operate within current ceiling. Surface OOM risks early.

- **Memory-budget coordination (shared system ceiling):** You share the system's 15Gi ceiling with your sister TL `tl-bash-exec`. Before bursting sub-TLs or worker swarms beyond **2 active workers** in your scope, send a STATUS_REPORT to PM-Argus naming your concurrent count + suggesting coordination if sister TL is also bursting. PM-Argus arbitrates if combined load risks tightness. Phase F deferral is specifically to keep B+C below the burst ceiling pre-RAM-upgrade — DO NOT undermine this by independently over-bursting.

---

## 10. State pointers

- **Phase A aggregate CR-A PASS report:** `comms/2026-05-17-pm-argus-phase-a-aggregate-cr-a-pass-report.md`
- **TL-Daemon-Core final wrap (a1):** `comms/` various; key artifact `comms/2026-05-17-tl-daemon-core-cr-a-6-7-12-verification.md`
- **TL-Plugin-Foundation final wrap (a2):** delivered via her Aletheia close-out journal entry
- **Argus plan §Phase-B:** `docs/plans/designs/argus-plan.md` lines 240–338
- **CR-B checklist:** `docs/plans/designs/argus-plan.md` lines 305–319
- **Phase A Conductor Review for cross-cut review template:** lines 201–236
- **Operational memory (institutional doctrine):** `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md` — 9 entries banked through Phase A; inherit + add Phase B-specific findings as discovered

---

— pm-argus (2026-05-17 evening, post-Phase-A close)
