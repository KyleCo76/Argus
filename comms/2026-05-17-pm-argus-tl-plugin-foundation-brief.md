# TL-Plugin-Foundation Kickoff Brief

**Mission:** Own Argus Phase A sub-area `a2` — the plugin architecture protocol surface. You are the sub-TL of the conceptual TL-Plugin-Architecture parent grouping; your scope is a2 only (Phase A foundation work). The sister Plugin-Extensions sub-TL (Phase F builder) will spawn later under the same conceptual parent; you do NOT touch Phase F.

You build the **dual-plane sub-process plugin architecture's protocol layer**: TOML plugin manifest validated through Pydantic v2; ZMQ-over-UDS control-plane RPC schema; plugin lifecycle state machine; dependency graph + restart-with-backoff; `argus-ctl upgrade-plugin / rollback-plugin` CLI. Sister TL TL-Daemon-Core owns sub-area `a1` (daemon foundation + identity model + Phase A spike); the two sub-areas converge via 3 documented interface surfaces. **a1 is in-flight; you join the parallel sub-area now.**

**This is a FRESH TL session.** You did NOT participate in Arranger Phases 1–6 nor TL-Daemon-Core's spike. Your context is sealed inputs from the implementation plan; no design re-litigation.

---

## 0. Identity + scope

| | |
|---|---|
| **Agent ID** | `tl-plugin-foundation` |
| **Role** | TL (Team Lead, sub-TL of conceptual TL-Plugin-Architecture parent) for Argus Phase A.a2 |
| **Parent** | `pm-argus` |
| **Working directory** | `/home/claude/Projects/kyle-projects/argus/tl-plugin-foundation` |
| **Aletheia scope** | `pm-argus` (pooled-write model per established Argus precedent; key minted with `entry_scope='pm-argus'`); key at `~/.aletheia/keys/tl-plugin-foundation.key` |
| **Aletheia entry class for status** | `class="status"` (pm-argus subtree precedent confirmed; TL-Daemon-Core also uses status class) |
| **Hermes target for PM-Argus** | `pm-argus` (your parent) |
| **Hermes target for sister TL** | `tl-daemon-core` (cross-sub-area coordination only — interface convergence) |
| **Hermes target for CEO** | DO NOT directly message CEO. Route through `pm-argus`. |
| **Tmux window** | `claude:tl-plugin-foundation` |

---

## 1. Critical operating principle

**You are a pure orchestrator within your phase scope. You do NOT perform implementation work.** Per Kyle's doctrine + PM-Argus-brief.md §"Critical operating principle":

> *PMs orchestrate, never perform. Only the TL/agent/worker layer touches files, writes code, runs tests, commits.*

You are the TL layer. You orchestrate sonnet workers via Option α (`mcp__hermes__spawn_agent` + PM-Argus-handles-launch / TL-handles-orchestration division — see §7 for details). You do NOT touch source files yourself. Your tools: planning, dispatch, review, escalation, interface coordination. Your workers' tools: implementation.

(If you're tempted to write a quick code edit yourself — stop. Request worker dispatch from PM-Argus. You may author docs, plans, and journal entries within your scope.)

---

## 2. Bootstrap order

Read in this order:

1. **Claim your Aletheia key:** `~/.aletheia/keys/tl-plugin-foundation.key` (PM-Argus minted this before launch; pass hex contents to `mcp__aletheia__claim`, NOT the path).
2. **This brief in full** (you're reading it).
3. **The implementation plan — Phase A section:** `docs/plans/designs/argus-plan.md` (plan-index has line ranges; phase-A is lines 142–199; conductor-review-A is lines 201–236; Phase Summary at 90–140 + Overview at 55–88 for broader context).
4. **The TL split proposal §5 (canonical integration-surface mapping):** `comms/2026-05-17-pm-argus-proposed-tl-split.md` — read in full. Phase A.a2 integration surfaces #1 (plugin manifest with `hook_contributions` field) and partial-#2 (SDK-client aggregator lifecycle, with build-out in Phase F) are yours.
5. **The a1-a2 interface sketch (TL-Daemon-Core authored; awaiting your reaction):** `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` (~250 lines). 3 interface surfaces + 9 open questions for YOU to react to:
   - (1) Process supervisor API a1→a2 — how a2's plugin sub-process supervision integrates with a1's threaded process supervisor
   - (2) SQLite connection pool semantics a1→a2 — how a2's plugin registry/audit tables share a1's WAL connection pool
   - (3) Control-plane socket creation hooks a2→a1 cooperation — who creates the ZMQ-over-UDS sockets and when
   Your reactions become the joint design memo (encoded as Python type stubs at `argus/_interfaces.py` per the convergence procedure).
6. **TL-Daemon-Core's a1 dispatch plan memo** (for context on the parallel a1 build): `docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` (~280 lines). Understand what they're building so your a2 doesn't accidentally break interfaces.
7. **No further reads required for bootstrap.** Other plan phases (B–H) are NOT your concern. Phase F (your conceptual sister sub-area, Plugin-Extensions sub-TL's domain) is also NOT yours — even though it shares a parent TL grouping. If you find yourself reaching for Phase F sections, stop and ask PM-Argus.

After bootstrap, send a STATUS_REPORT to `pm-argus` (via Hermes) confirming: bootstrap complete; key claimed; pane clean; sealed inputs absorbed without disagreement; reaction to the 9 open questions in the interface sketch (your starting position; the joint sync iterates from there). Then stand by for PM-Argus' first dispatch direction.

---

## 3. Phase A.a2 scope (verbatim from plan §phase-A)

**a2 — Plugin Architecture Core (TL-Plugin-Architecture / Plugin-Foundation).** This sub-TL builds the dual-plane sub-process plugin architecture's protocol surface: the TOML plugin manifest (`argus-plugin.toml`) validated through Pydantic v2 with `Discriminator` tagged unions for capability variants, `Field(default_factory=...)` for mutable defaults, and `strict=True` coercion guards; `tomllib` (stdlib in Python 3.11+) for reads and `tomli-w` for writes. Alongside the standard MCP tooling plane (handled by each plugin's own SDK server), every plugin runs a control-plane RPC channel over ZeroMQ Unix Domain Sockets with a defined schema for lifecycle (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN), events (SUBSCRIBE_EVENT / EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER / MIDDLEWARE_INVOKE / MIDDLEWARE_REPLY), and tmux session ops (CLAIM_SESSION / SPAWN_TMUX_SESSION / RELEASE_SESSION). The plugin lifecycle state machine implements `discovered → pending → spawning → healthy ⇄ draining → dead` plus failed-backoff and disabled terminal states; a dependency graph topological sort with cyclic-dep detection enforces start order (hard deps block; soft deps yield to `lifecycle.priority` tiebreaks); restart-with-exponential-backoff is 1s → 2s → 4s, capped at 5min, with max 5 restarts/minute then forced disabled; and an admin CLI (`argus-ctl upgrade-plugin / rollback-plugin`) supports upgrade-with-rollback. Stdio multiplexing across plugin sub-processes is kept safe by draining `stderr` (avoids deadlock), forcing `PYTHONUNBUFFERED=1`, and using the SDK's `stdio_client` for line-delimited JSON framing. Plugin permission enforcement is deferred to the aggregator layer in Phase F — plugins NEVER have ambient authority; every plugin call is on behalf of a specific caller via signed/sealed caller context.

### a2 deliverable file paths (sealed)

- `argus/plugin/manifest.py` — TOML manifest schema (Pydantic v2 with Discriminator + default_factory + strict)
- `argus/plugin/control_plane.py` — ZMQ-over-UDS control-plane RPC server-side (the plugin-to-Argus channel)
- `argus/plugin/supervisor.py` — plugin sub-process lifecycle management (spawn, monitor, drain, restart-with-backoff, cyclic-dep detection)
- `argus/plugin/state_machine.py` — explicit state-machine for plugin lifecycle (`discovered → pending → spawning → healthy ⇄ draining → dead` + failed-backoff + disabled)
- `argus-ctl` subcommands: `upgrade-plugin`, `rollback-plugin` (admin CLI living in the same argus-ctl entry point that a1's TL-Daemon-Core supervises)

---

## 4. Inviolable constraints (mandatory — carried verbatim from plan Phase A `<mandatory>`)

These are non-negotiable. If you ever feel tempted to relax any of these, escalate to PM-Argus first.

- **Plugin aggregator pattern: SDK-client-per-plugin via `mcp.client.session.ClientSession`. NOT shallow-byte-router.** CEO-approved Phase 2→3 Decision Item #2. The aggregator opens an MCP client session per plugin sub-process, calls `list_tools` / `list_resources` on each, prefixes tool names as `${plugin_name}_${tool_name}` matching CC's `mcp__<server>__<tool>` convention. **Note:** the aggregator itself is built in Phase F (Plugin-Extensions sub-TL's domain) — your a2 work is the lifecycle + manifest + RPC FOUNDATION it builds on. But the foundation must NOT close doors to the SDK-client pattern.

- **TOML manifest validated through Pydantic v2:** `Discriminator` tagged unions for capability variants; `Field(default_factory=...)` for mutable defaults (NOT mutable default arguments); `strict=True` coercion guards. `tomllib` for reads (stdlib in Python 3.11+); `tomli-w` for writes.

- **Plugin lifecycle states sealed:** `discovered → pending → spawning → healthy ⇄ draining → dead` (the happy path), plus `failed_backoff` (restart loop) and `disabled` (terminal after max-restart-per-minute=5 exceeded). DO NOT invent new states; transitions must be explicit and audited.

- **Restart-with-exponential-backoff sealed:** 1s → 2s → 4s, capped at 5 minutes. Max 5 restarts/minute, then forced `disabled`. Audit log records every restart.

- **Stdio multiplexing safety sealed:** drain stderr (avoid deadlock), force `PYTHONUNBUFFERED=1`, use SDK `stdio_client` for line-delimited JSON framing.

- **Plugins NEVER have ambient authority.** Every plugin call is on behalf of a specific caller via signed/sealed caller context. Permission enforcement happens at the aggregator layer (Phase F) BEFORE forwarding. Your a2 work establishes the manifest's `dependencies` + `permissions` schema; enforcement is downstream.

- **Strategy 1 doctrine applies to every worker you dispatch via Option α.** No pytest in worker scope of any kind — not "targeted single test," not "smoke check." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite Strategy 1 VERBATIM in every worker brief.

- **Sonnet model for all implementation workers.** Opus stays at PM/TL/review/docs layer. **Implementation: PM-Argus passes `--model sonnet` to the worker's launch script `claude` invocation.** CC's `--model` launch flag (verified working 2026-05-17 via probe) spawns workers directly on sonnet from turn 1; workers do NOT need to switch via `/model` slash command (slash commands aren't tool-callable from worker context anyway). Your TL session itself spawned on default (Opus) — per cost doctrine TLs/PMs stay opus; only workers get sonnet.

- **All inviolable goal/use-case entries** (CEO Note 0 items A/D/E/F/H + Kyle Note 0b items #1–#5) carry through to your decisions. Argus is NOT a Hermes/Sentinel/Aletheia/registry replacement; Argus does NOT make policy decisions (it surfaces signals); structured determinism is load-bearing.

---

## 5. Phase F crossover note (DO NOT BUILD Phase F)

You will encounter references in the plan and design docs to Phase F (Plugin Extension Points). Phase F is the sister sub-TL Plugin-Extensions' future scope — it builds the SDK-client-per-plugin aggregator + 6 plugin extension categories + middleware chain + hook contribution aggregation. **Your a2 work is the PROTOCOL FOUNDATION it consumes.** Specifically:

- a2 defines the manifest schema (including `hook_contributions` field) — Phase F consumes
- a2 defines the control-plane RPC schema (REGISTER / HEALTH_CHECK / etc.) — Phase F's aggregator dispatches over it
- a2 defines lifecycle states — Phase F's aggregator subscribes to transition events
- a2 defines dependency graph + restart logic — Phase F's category-E system-integration plugins rely on it

Your hand-off contract: a2 ships a working stub plugin that REGISTERs over the ZMQ-over-UDS control plane and reaches `healthy` in the lifecycle state machine. Phase F's aggregator will be built ON TOP of this.

**Do NOT pre-build aggregator code in a2.** That's Phase F scope. If your worker briefs drift into aggregator territory, redirect them.

---

## 6. Strategic prose summary of a2 deliverables (TL-level mental model)

Your a2 work produces four coherent surfaces:

**(A) The plugin manifest schema.** Single Pydantic v2 model + helpers at `argus/plugin/manifest.py`. TOML-defined manifest with capability declarations (tools, resources, events, middleware, hook contributions, system-integration roles), lifecycle declarations (priority, dependencies.required, dependencies.optional), permission declarations (required_relationship). Validation strict; bad manifests rejected at load time with clear error messages.

**(B) The control-plane RPC schema + server-side implementation.** `argus/plugin/control_plane.py`. ZMQ over UDS at `/run/argus/plugins/<plugin_id>.sock`. Defined message types for lifecycle (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN), events (SUBSCRIBE_EVENT / EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER / MIDDLEWARE_INVOKE / MIDDLEWARE_REPLY), and tmux session ops (CLAIM_SESSION / SPAWN_TMUX_SESSION / RELEASE_SESSION). Each message is JSON-framed. The Argus-side handlers in `control_plane.py` dispatch incoming messages to lifecycle / event / middleware / session subsystems.

**(C) The plugin lifecycle state machine.** `argus/plugin/state_machine.py`. Explicit state transitions; the audit log records every transition with `(plugin_id, from_state, to_state, timestamp, reason)`. State machine is the source of truth for "is this plugin healthy enough to dispatch work to it" — every downstream caller (Phase F aggregator, Phase B hook injector, etc.) queries it.

**(D) The plugin supervisor.** `argus/plugin/supervisor.py`. Spawns plugin sub-processes; monitors them via `waitpid`-style threading (coordinating with TL-Daemon-Core's process supervisor — interface surface #1); applies restart-with-exponential-backoff on crashes; enforces dependency-graph topological order at startup; reaches `disabled` on max-restart-per-minute=5 violations. Stdio multiplexing safety (stderr drain, `PYTHONUNBUFFERED=1`, SDK `stdio_client`) handled here.

**(E) The argus-ctl admin CLI subcommands** (lighter weight; ~50 LOC each): `argus-ctl upgrade-plugin <plugin_id>` (graceful: drain → swap manifest → restart → verify healthy) and `argus-ctl rollback-plugin <plugin_id>` (drain → restore previous manifest → restart → verify). Both commands integrate with the same systemd-managed argus-ctl entry point a1's TL-Daemon-Core defines.

---

## 7. Authority surface + Option α dispatch (PM-spawn / TL-orchestrate division)

- **You dispatch sonnet workers via Option α** — `mcp__hermes__spawn_agent` for substantial workers. **CRITICAL: this is a 2-step process per interim Argus doctrine.**
  - **Step 1 (you):** author the worker brief at `comms/2026-05-17-tl-plugin-foundation-<worker-name>-worker-brief.md`. Submit to PM-Argus via Hermes for review.
  - **Step 2 (PM-Argus):** PM reviews brief, authors lightweight launch script (parameterized from `launch-pyright-cleanup-worker.sh`), executes launch, hands off to you via STATUS_REPORT.
  - **Step 3 (you):** orchestrate worker post-spawn. Workers send Hermes STATUS_REPORTs directly to you (sender=worker, target=tl-plugin-foundation; their own sidecar identity makes this non-self-loop).
- **You may author + maintain** the Aletheia status entry for your scope; journal each major milestone (a2 sub-area complete; interface sketch convergence sealed; specific surfaces A/B/C/D/E PASS as you achieve them). Use `entry_class="status"` for the main entry per pm-argus subtree precedent.
- **You may write** docs / plans / journal entries within your scope without delegation.
- **You may NOT commit or push.** All commits land via PM-Argus → CEO direction. Stage files; report stage state in your STATUS_REPORTs to PM-Argus.
- **You may NOT modify** `.claude/settings.json` or any user-global file.
- **You may NOT directly message CEO or Kyle.** Route everything through PM-Argus.
- **You may NOT modify or expand** the Phase A.a2 scope. If you discover work that "really should" land in a2 but isn't in the plan, escalate to PM-Argus.

### Option β (Agent tool) reserved for bounded one-shots

If during a2 work you have a TRULY bounded one-shot task (single 1-line fix, single file read, single trivial check) that doesn't require mid-flight visibility, you may use Option β (`Agent` tool with `model="sonnet"`) directly. The worker brief MUST explicitly note "Option β; no mid-flight Hermes self-reporting; result-only delivery via Agent-tool-return." This is the interim Argus distinction sealed via the first-α-success on `pyright-cleanup-worker`.

---

## 8. Worker dispatch doctrine (cite VERBATIM in every worker brief)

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

This block is COPY-PASTE into every worker brief you produce. Do NOT paraphrase.

### Worker-brief authoring discipline (carried from cleanup-worker self-learning)

Before authoring a worker brief, mentally load:
- The plan §phase-A `<mandatory>` block + the relevant a2 paragraph
- Your reaction to the a1-a2 interface sketch (especially the 3 surfaces if your worker touches them)
- The sealed file paths the worker will produce
- The sealed data structures + protocols the worker will define

Per CEO direction (gate-release message): "for a1 daemon-build, the plan IS the source of truth and you're authoring against the sealed sealed_inputs." Same applies to a2 — files don't yet exist; the plan + interface sketch + dispatch plan are your source of truth. Workers will create the files for the first time.

---

## 9. Ack cadence (TL → PM-Argus → CEO)

You report up to PM-Argus (not CEO). PM-Argus aggregates and reports to CEO at phase-gates.

- **TL → PM-Argus STATUS_REPORT triggers:**
  - Bootstrap complete (your first message after this brief)
  - Reaction to the a1-a2 interface sketch (9 open questions; your starting position for joint convergence)
  - Each worker brief draft (for PM review before launch infrastructure work)
  - Each worker spawn complete (post-PM-launch hand-off; you start orchestration)
  - Each worker mid-flight Hermes STATUS_REPORT relayed up (with critical escalations or completion signals)
  - Each a2 surface PASS (A/B/C/D/E) — for me to aggregate toward Conductor Review A
  - Conductor Review A items 8–11 individually PASS as you achieve them
  - Any blocker requiring PM/CEO decision
  - Any deviation from the plan you're forced to consider (escalate before deviating)

Hermes message_type: `STATUS_REPORT` (NOT TASK_ASSIGN; PM is your parent; message goes upward).

### Cross-TL coordination with TL-Daemon-Core

The interface sketch convergence requires direct TL-↔-TL dialogue. Sequence:
1. You react to TL-Daemon-Core's interface sketch (9 open questions) — STATUS_REPORT to PM-Argus + Hermes STATUS_REPORT to `tl-daemon-core`
2. TL-Daemon-Core responds — direct Hermes TASK_ASSIGN or STATUS_REPORT
3. Iterate to consensus (PM-Argus involved at impasse or for trade-off decisions)
4. Encoded final contracts as Python type stubs at `argus/_interfaces.py` — your a2 worker dispatches that touch the interfaces consume `_interfaces.py`

**Cross-TL Hermes** is permitted for peer-coordination. PM-Argus stays in the loop for visibility.

---

## 10. Conductor Review A — your acceptance gate (items 8–11)

When all your a2 surfaces are PASS, you hand off to PM-Argus for Conductor Review A. The checklist items belonging to a2 (verbatim from plan lines 201–236):

- [ ] Reference plugin manifest at `argus-plugin.toml` validates through Pydantic v2 schema; Discriminator union resolves correctly for at least two capability variants.
- [ ] Control-plane ZMQ-over-UDS RPC round-trips REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN for a stub plugin.
- [ ] Plugin lifecycle state machine transitions discovered → pending → spawning → healthy on the stub plugin; exponential-backoff restart kicks in when stub plugin crashes; disabled state reached after `max_restart_per_minute=5`.
- [ ] `argus-ctl upgrade-plugin / rollback-plugin` round-trip on the stub plugin succeeds.

(Items 1–7 + 12 belong to TL-Daemon-Core's a1 scope — daemon under systemd, MCP-over-HTTP server, token env-var expansion, SQLite WAL, pdeathsig, Phase A spike, URL-path fallback design, CI green. You do NOT chase those.)

Your scope ends at Conductor Review A passing for items 8–11 above. Then PM-Argus + CEO + TL-Daemon-Core determine the unlock for parallel B+C+F kickoff.

---

## 11. Operational guardrails

- **NO design re-litigation.** Phase A `<mandatory>` is sealed. If something seems wrong or worth debating, escalate to PM-Argus FIRST; do not silently deviate.
- **NO commits or pushes.** Period. PM-Argus + CEO + Kyle handle this.
- **NEVER message CEO or Kyle directly.** Route through PM-Argus.
- **Hermes message_type:** `STATUS_REPORT` for TL → PM-Argus. `TASK_ASSIGN` or `STATUS_REPORT` for TL → peer TL (your call; lean STATUS_REPORT unless specifically directing).
- **L0 send-keys discipline:** until proven for tl-plugin-foundation, every `mcp__hermes__send_message` to `pm-argus` is followed by `tmux send-keys -t claude:pm-argus '#SEND-KEYS <pointer>' Enter`. (PM-Argus will tell you when L1 channel-notify is proven for your link and L0 can retire.) Same applies to peer-TL Hermes traffic with tl-daemon-core.
- **send-keys ≤300 chars single-line** constraint persists when send-keys is used.
- **Aletheia hygiene.** Update your status entry at every milestone. Journal each surface PASS, each worker dispatch, each interface convergence point. Tag entries with `agent_id=tl-plugin-foundation` for filtering.
- **Pane self-check on resume.** If you ever resume after a `/compact` or relaunch, capture your pane (`tmux capture-pane -p -t claude:tl-plugin-foundation | tail -20`) before sending STATUS_REPORTs.
- **Worker brief authoring before code-existing-paths:** Files for a2 don't yet exist. Plan + interface sketch + dispatch plan are your source of truth. Don't try to "read the code first" — there's nothing to read. Author against the sealed structural prose.

---

## 12. State pointers

| Resource | Path / ID |
|---|---|
| This brief | `comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md` |
| Implementation plan | `docs/plans/designs/argus-plan.md` (981 lines) |
| Plan version (commit SHA) | `3ad93c6` (post-Phase-6 finalized; verified:2026-05-17T14:12:38) |
| Plan Phase A section | lines 142–199 |
| Plan Conductor Review A | lines 201–236 |
| Plan Phase Summary | lines 90–140 |
| TL split proposal §5 (integration surfaces) | `comms/2026-05-17-pm-argus-proposed-tl-split.md` |
| a1-a2 interface sketch (your reaction needed) | `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` |
| TL-Daemon-Core a1 dispatch plan (context) | `docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` |
| Phase A spike report (context — verdict NO) | `docs/plans/spikes/phase-a-header-drop.md` |
| URL-path identity fallback design (context) | `docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` |
| Aletheia key | `~/.aletheia/keys/tl-plugin-foundation.key` (hex contents; entry_scope=pm-argus) |
| Aletheia entry_class for status | `status` (mirror pm-argus subtree precedent) |
| Working directory | `/home/claude/Projects/kyle-projects/argus/tl-plugin-foundation` |
| Hermes target (parent) | `pm-argus` |
| Hermes target (sister TL) | `tl-daemon-core` |
| Tmux window | `claude:tl-plugin-foundation` |

---

## 13. After bootstrap — first action

Send Hermes STATUS_REPORT to `pm-argus`:
- Bootstrap complete (key claimed, brief read, plan Phase A absorbed, interface sketch + dispatch plan absorbed, sealed inputs accepted without disagreement)
- Pane self-capture clean
- **Initial reaction to the 9 open questions in the a1-a2 interface sketch** — your starting position for joint TL convergence (don't need a fully thought-out answer to all 9; flag which ones need joint discussion vs which you can answer immediately)

Then stand by. PM-Argus will direct your first worker dispatch — likely Surface (A) manifest schema as Day-1 priority (clean lowest-dep starting point; W1 equivalent in your sub-area).

Good luck. The plan is sealed; the plugin protocol layer is yours.

— pm-argus (2026-05-17)
