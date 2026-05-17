# Arranger Phase 4 Deliverable — Argus Phase Structure + Time-Budgets + v1.5 Fallback

**From:** pm-argus
**To:** ceo-1
**Date:** 2026-05-17
**Re:** Phase 4 PASS — phase structure, parallelization, danger files, time-budgets, critical-path Gantt, v1.5 standalone-fallback sketch.

Consumer model: this document is for CEO + PM-Argus + TLs. Strategic prose; TLs further decompose at dispatch time.

---

## 1. Phase Structure (waterfall A→H per Topic 10)

| Phase | Topics | Title | Hard deps | Headline deliverable |
|---|---|---|---|---|
| **A** | 1, 6 | Daemon foundation + plugin architecture core | — | Argus daemon (Python, systemd Type=notify, MCP-over-HTTP via `mcp.server.lowlevel.Server` + Starlette/Uvicorn), SQLite WAL setup, plugin manifest schema (TOML + Pydantic v2), control-plane RPC schema (ZMQ over UDS), threaded process supervisor (`waitpid`/heartbeats/SIGKILL), `pdeathsig`, plugin lifecycle state machine, dependency graph, restart-with-backoff, upgrade-with-rollback. **Includes single-day Phase A spike (GitHub #28293 header-drop verification + URL-path fallback design).** |
| **B** | 2 | Hook injection + state observation + claimed-session model | A | Hook injection via **Option B (command-path ownership)** — Argus owns matcher groups whose `command` field starts with `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`; user hooks untouched. HTTP hook POST endpoint at `/hooks/event` with `X-Argus-Token` validation. Hybrid state observation (`ps -t` for liveness + hooks for semantic; disagreement >5s → `state_diverged`). Claimed-session model with auto-claim + classification (`present:user-interactive` / `present:rogue` / `present:unknown`). Hooks-drift detection. |
| **C** | 3 | Bash exec wrapper | A | 7 patterns: lazy exec pane spawn, serial command queue per session, sentinel-bracketed output capture via `tmux pipe-pane`, PWD/env tracking via POSIX echo, config-driven interactive detection (15s no-output + pattern match), signal escalation (SIGTERM → SIGKILL +5s), 500-line truncation + `tail_command` resource. Stateful exec pane contract. Background process tracking via `pgrep --parent`. |
| **D** | 4 | Lifecycle primitives | B + foundation | `close_session` (process-group kill via setsid + kill(-pid)), `interrupt_session` (Ctrl+C to CC pane), `compact_session` (send-keys `/compact` with `#SEND-KEYS` tag for Sentinel coexistence), 10s/30s primary-lock heartbeat with sha256-hashed break-glass token, stalled-detection-with-autopsy (**Kyle Note #1: once-per-transition; no spam**), yield/reclaim ("Take the Wheel") with primary-auth/break-glass-auth split, daemon-restart reconciliation. |
| **E** | 5 | Cross-session permissions | A + B | Router-level enforcement BEFORE handler dispatch. Ancestor walk (depth-10) + peer-read for resources + primary super-admin. **`parent_agent_id` inferred from `X-Argus-Agent-Id` header (Kyle Note #3).** Signed/sealed caller context for plugin forwarding (plugins NEVER have ambient authority). Errands excluded from peer-read (parent-only visibility). |
| **F** | 7 | Plugin extension points | A | **SDK-client-per-plugin aggregator (per Phase 3 Item #2)** — host uses `mcp.client.session.ClientSession` per plugin; tool-name prefixing `${plugin_name}_${tool_name}`. 6 plugin categories A-F (tools, events fire-and-forget, middleware req/rep with 1s timeout, tmux session ops, system-integration composition, hook contributions). Stdio multiplexing safe pattern (drain stderr, `PYTHONUNBUFFERED=1`, SDK `stdio_client` for framing). |
| **G** | 9 | Hermes integration v1 (consumer) | A + F | ZMQ admin-socket client to `ipc:///run/orchestrator/admin.ipc`. Event subscription: `MESSAGE_SENT`, `MESSAGE_READ`, `AGENT_REGISTERED`, `AGENT_UNREGISTERED`. Inbox resource `mcp://sessions/{agent_id}/inbox`. Forward-looking design notes for v2 Hermes-as-plugin migration (control-plane RPC schema accommodates). |
| **H** | 8 (= v1.5) | Workforce/Errand plugin | F + G | Plugin manifest declares **Hermes as `dependencies.required` (Kyle Note #5: HARD dep)**. Dispatch flow: parent calls `dispatch_errand(prompt)` → router infers parent from header → per-parent hidden tmux session `<parent>-errands` → spawn CC via `launch_cc_session` → three-layer instruction injection (Layer 1 `@<abs-path>` universal template + Layer 2 Launch Context block + Layer 3 user prompt — **Kyle Note #2**). Dual close-on-idle (Signal A Stop hook + 30s; Signal B Hermes `complete:` message). `errand-instructions.md` authored at this phase. |

**Total: 8 phases. v1 = A–G; v1.5 = H.**

---

## 2. Dependency Graph + Parallelization

```
            ┌──────────────────────────────────────┐
            │ A: Daemon foundation + plugin core   │  (5-8 worker-days)
            │   Sub-parallel: a1=core, a2=plugin    │
            │   Includes Phase A spike (1 day)      │
            └──┬─────────┬─────────┬────────────────┘
               │         │         │
               ▼         ▼         ▼
            ┌────┐    ┌────┐    ┌────┐
            │ B  │    │ C  │    │ F  │  ◄── 3-way parallel after A
            │hooks│   │bash│    │plug│      (different files; depend
            │+   │    │exec│    │ext │       only on A's outputs)
            │state│   │    │    │    │
            └─┬──┘    └────┘    └─┬──┘
              │                   │
              ▼                   ▼
            ┌────┐              ┌────┐
            │ D  │              │ G  │  ◄── after B and F
            │life│              │herm│      (independent of each other)
            │cycl│              │v1  │
            └────┘              └─┬──┘
              │                   │
              └────────┬──────────┘
                       ▼
                    ┌────┐
                    │ E  │  ◄── permissions integrates everywhere;
                    │perm│       ship by F-complete; minimal blocking
                    └────┘
                       │
                       ▼
                    ┌────┐
                    │ H  │  ◄── Workforce v1.5
                    │work│      requires F + G
                    │force│
                    └────┘
```

**Critical path:** A → F → G → H (longest sequential chain via plugin platform + Hermes + Workforce).

**Sub-parallelism within Phase A:**
- a1 = daemon core (HTTP MCP server + systemd + SQLite + Phase A spike)
- a2 = plugin architecture core (manifest schema + RPC schema + lifecycle state machine + dependency graph)
- Two workers can split a1/a2 once A's interface contract is sketched (~Day 1-2)

**3-way parallel after A:** B + C + F can run concurrently with 3 TLs (or 2 TLs serializing B+C while F runs alongside).

**2-way parallel after B+F:** D + G concurrent. E can start once registry+state available; integrates everywhere; best to ship E by F-completion (E is a thin enforcement layer, low LOC).

---

## 3. Integration Surfaces (cross-phase contracts; Conductor verification items)

| # | Surface | Phases | Contract | Conductor verification |
|---|---|---|---|---|
| 1 | Plugin manifest schema with hook_contributions field | A → B, F, H | Manifest `[hook_contributions]` section accepts arbitrary plugin-declared hook entries; A defines schema; B aggregates into `.claude/settings.json` per Option B; F is the registration mechanism; H exercises it for `errand-instruction-injector` | At end of A: schema file exists + Pydantic model parses sample manifests including a hook_contributions block |
| 2 | SDK-client aggregator API | A → F → G, H | A provides `mcp.client.session.ClientSession` lifecycle helpers; F implements per-plugin client pool with tool-name prefix routing; G and H register plugins via this | At end of F: a smoke-test plugin registers + tools are exposed via Argus' unified MCP surface |
| 3 | State observation events → stalled detection | B → D | B emits state events (PreToolUse/PostToolUse/Stop) via HTTP POST; D subscribes/queries for stalled correlation (Stop + in-progress + threshold) | At end of D: simulated stalled-state triggers `on_session_stalled` event exactly once per transition |
| 4 | X-Argus-Token validation everywhere | A → B, E, F | A defines token issuance/storage; B's hook POST validates token; E's router validates token on every MCP request; F propagates signed caller context to plugins | At end of E: tampered tokens are rejected on hook POST + MCP request; valid tokens propagate to plugin calls |
| 5 | Hermes admin socket event consumption | A → G → H | A provides ZMQ client infrastructure; G subscribes to admin-socket events; H's Signal B close-on-idle filters MESSAGE_SENT events with `^complete:` regex | At end of G: simulated Hermes message_sent event reaches an Argus event consumer with correct payload shape; H's Signal B fires correctly when test errand sends `complete:` |
| 6 | `.claude/settings.json` ownership convention | B + F → H | B writes Argus' own hooks; F aggregates plugin hook contributions; H is a plugin that contributes its own hook; ALL use Option B command-path convention so ownership-by-grep works | At end of F: `grep ${ARGUS_PROJECT_DIR}/hooks/ .claude/settings.json` enumerates exactly Argus + plugin-aggregated entries |
| 7 | Permission walk uses denormalized parent_id | A → E, D, H | A's session registry table denormalizes parent_id; E's router walks the chain; D's break-glass auth checks primary; H's errand_id maps to parent via registry | At end of E: depth-10 ancestor walk returns correct chain for nested test fixture; cyclic parent (artificially) is detected + rejected |
| 8 | Three-layer instruction injection contract | F → H | F's hook_contributions mechanism delivers the first-fire UserPromptSubmit hook payload; H builds Layer 1 (@-prefix universal template) + Layer 2 (Launch Context block) + Layer 3 (user prompt) | At end of H: a dispatched errand receives all three layers in order; Launch Context contains parent_agent_id + errand_id + dispatched_at |

---

## 4. Danger Files

| File | Phases that write | Coordination mechanism |
|---|---|---|
| `.claude/settings.json` (per managed CC session) | B (Argus' own hooks), F (plugin hook contributions aggregation), H (errand-workforce contributions via F) | All writes funnel through B's injector module; F+H register contributions to B's aggregator. B owns the file; F/H express intent via control-plane RPC. ONE writer per file. **Annotate in plan: `<!-- danger-file: .claude/settings.json shared-with="phase:B,F,H" -->`** |
| `~/.argus/argus.db` (Argus core SQLite) | A (creates schema), B (state records), D (lifecycle log, autopsy), E (perm cache), F (plugin registry), G (Hermes event mirror), H (errand records) | Schema in A; subsequent phases add tables but never alter A's. WAL mode + `busy_timeout=5000` makes concurrent reads/writes safe. Migration discipline: NEW tables only post-A; ALTERs require schema_version bump documented in plan. |
| `argus.toml` (operator-edited config) | Read-only from Argus' perspective in v1 (per Phase 3 Decision 2) | Phase 3 settled: Argus does NOT write back to `argus.toml`. Future `argus-ctl set-config` would require `tomlkit` — deferred. |
| Per-plugin SQLite (`~/.argus/plugins/<name>/state/*.db`) | F (defines pattern), each plugin (H first) creates its own | A defines the WAL + busy_timeout pattern in a shared helper; each plugin namespace-isolates its own DB. Not a true danger file (one writer per DB) but pattern uniformity required. |

---

## 5. Per-Phase Time-Budgets (planning-fallacy aware; ranges, not precision)

**Caveat known unknown:** v1 scope is materially bigger than the brainstorm's "1-3 days" original framing (per Topic 10 settlement). These estimates assume sonnet workers for implementation; opus for TL review/integration. Planning-fallacy correction not applied — these are nominal; expect 30-50% overrun is normal for novel platform work.

| Phase | Worker-days | TL-days | PM-Argus-days | Wall-clock (with 2 workers parallel where possible) |
|---|---:|---:|---:|---:|
| **A** Foundation + plugin core | 5–8 | 2–3 | 0.5–1 | 4–5 days (with a1+a2 sub-parallel) |
| **B** Hooks + state + claim | 3–5 | 1–2 | 0.3 | 3–4 days |
| **C** Bash exec | 3–4 | 1 | 0.3 | 3–4 days |
| **D** Lifecycle primitives | 4–6 | 1–2 | 0.5 | 4–5 days |
| **E** Permissions | 2–3 | 1 | 0.3 | 2–3 days |
| **F** Plugin extension points | 4–6 | 1–2 | 0.5 | 4–5 days |
| **G** Hermes integration v1 | 2–4 | 1 | 0.3 | 2–3 days |
| **H** Workforce v1.5 | 4–6 | 1–2 | 0.5 | 4–5 days |
| **Totals (v1+v1.5)** | **27–42** | **9–14** | **3.4–4.7** | **see Critical-Path section** |

---

## 6. Critical-Path Gantt Sketch

**Optimistic (2 TLs + 3 workers in parallel, mid of range):**
```
Week 1: ████████████████ A (Days 1-5; a1+a2 sub-parallel)
Week 2: ████████ B (3-4d) + ████████ C (3-4d) + ██████████ F (4-5d) [3 TLs]
Week 3: ██████████ D (4-5d) + ██████ E (2-3d) + ██████ G (2-3d) [3 TLs]
Week 4: ████████████████ H (Days 17-21; Workforce v1.5) [1 TL]
─────────────────────────────────────
Total: ~21 working days (~4.2 calendar weeks)
```

**Realistic (2 TLs + 2 workers; high end of estimate range with planning fallacy):**
```
Week 1-2: A (8 days)
Week 3:   B+C (5 days; sequential within TL-pair)
Week 4:   F (6 days)
Week 5:   D + G parallel (6 days)
Week 6:   E (3 days)
Week 7:   H (6 days)
─────────────────────────────────────
Total: ~34 working days (~7 calendar weeks)
```

**Pessimistic (1 TL + 2 workers; no parallelism + planning fallacy):**
```
A (8) → B (5) → C (4) → D (6) → E (3) → F (6) → G (4) → H (6)
─────────────────────────────────────
Total: ~42 working days (~8.5 calendar weeks)
```

**Anthropic deadline anchor:** 2026-06-13 = Day 27 from 2026-05-17 = end of Week 5.5.

**Verdict:**
- **Optimistic (4.2 weeks):** v1+v1.5 ships on time. Requires 2-TL deployment + 3 workers parallel.
- **Realistic (7 weeks):** v1.5 misses Anthropic deadline by ~1.5 weeks; v1.5 standalone-fallback REQUIRED.
- **Pessimistic (8.5 weeks):** v1 alone barely fits in window; v1.5 fallback REQUIRED.

**Hard milestone for fallback trigger:** If A+B+F not all complete by **Day 12 (2026-05-29)**, switch to v1.5 standalone-fallback (Option B = stub Argus).

---

## 7. v1.5 Standalone-Mode-Compatible Fallback Plan

Triggered if v1 not on critical-path by 2026-06-06 (Day 20). Two options sketched per CEO direction.

### Option A — v1.5 ships as Hermes-channel-notification-only plugin (no Argus core dep)

**Mechanism:** Workforce/Errand spawning lives entirely in Hermes (or as a Hermes-plugin), using Hermes' wake-pump v5 channel-notification machinery to inject errand instructions instead of `@<abs-path>`.

**Required scope:**
- Hermes implements `dispatch_errand(prompt, parent_id)` as a new Hermes MCP tool
- Hermes manages per-parent hidden tmux sessions
- Hermes uses channel-notification with `content=<three-layer composition>` to deliver instructions
- Hermes handles dual close-on-idle (its own Stop-hook + `complete:` message)
- Argus is NOT installed; sessions don't go through Argus router

**Pros:**
- Decouples v1.5 from Argus v1 schedule entirely
- Reuses Hermes' wake-pump v5 work (already shipping)
- No new tmux orchestration needed by Argus

**Cons:**
- ~2 weeks of Hermes scope-creep (workforce spawning is NOT in Hermes' design)
- Abandons the original v1.5 plan (Topic 8 settlement); Argus v1 + v1.5 must merge later
- Hermes Workforce code becomes throw-away when Argus v1 + v1.5 ships
- Violates "Argus is the post-policy coordinator" architectural anchor (Memory `project_anthropic_subagent_policy_argus_dependency`)

**Verdict: NOT RECOMMENDED.** Scope-creep on the neighbor + abandons strategic intent.

### Option B — v1.5 ships as "stub Argus" with only Errand-required surfaces ✓ RECOMMENDED

**Mechanism:** Ship a minimal Argus daemon that has just enough to host the Errand plugin. Defer non-Errand surfaces to post-deadline v1 completion.

**Required scope (minimum stub):**
- **Phase A (full):** daemon foundation + plugin architecture core — non-negotiable; Errand is a plugin so plugin platform must exist
- **Phase B (partial):** hook injection + state observation — but only the subset Errand needs (`UserPromptSubmit` hook contribution for instruction injection; `Stop` hook for Signal A close-on-idle). Skip `present:rogue` classification, hooks-drift detection, full state-observer in v1.5
- **Phase F (full):** plugin extension points — Errand exercises Categories A (tools), B (event subscriptions), F (hook contributions); ship those 3 categories minimum
- **Phase G (full):** Hermes admin-socket consumer — for Signal B close-on-idle, this is non-negotiable per Kyle Note #5 (Hermes-required-dep)
- **Phase H (full):** Workforce/Errand plugin

**Excluded from stub (deferred to v1-completion):**
- **Phase C (bash exec):** not Errand-required
- **Phase D (lifecycle):** most of it — keep just `close_session` (Errand needs it for kill_errand)
- **Phase E (permissions):** partial — ship just ancestor-check for errand-targeted ops; defer peer-read + signed caller context to v1-completion

**Estimated stub-Argus + v1.5 ship: ~3 weeks** (with 2 TLs):
- Week 1: A (full) — ~5 days
- Week 2: B-partial + F-minimum + G in parallel — ~5 days (2 TLs)
- Week 3: H (Workforce) — ~5 days

**Pros:**
- Stays on Argus architectural path
- Eventually all of v1 ships; nothing gets thrown away
- v1.5 ships ~Day 15 (2026-06-01) — beats Anthropic deadline by 12 days

**Cons:**
- Full v1 ships after v1.5 (unusual order); requires re-engaging Phases C/D-rest/E-rest as v1-completion work
- Test coverage smaller at v1.5 ship; more brittle in production
- Sentinel stalled-pattern-detector retirement waits longer (depends on full Phase B + Phase D)

**Decision trigger criteria for activating Option B:**

If by **2026-05-29 (Day 12)**, the following are NOT all true:
1. Phase A complete + spike verified
2. Phase B and Phase F at least 50% complete
3. Phase G design clear

→ ACTIVATE Option B (stub Argus). Compress remaining v1 phases to stub-minimum scope. Ship v1.5 by ~2026-06-01. Resume full v1 completion post-Anthropic-deadline.

**Recommended:** Option B if fallback needed. Option A NOT pursued.

---

## 8. Carry-Forward Items into Plan (Phase 5 deliverables)

The Phase 5 plan sections will include the following annotations + cross-references:

- **Phase A:** Phase A spike (GitHub #28293 verification + URL-path fallback design) — single-day inline task; document fallback regardless of outcome per CEO direction
- **Phase A:** Q10 citation (`Anthropic Claude Code memory docs https://code.claude.com/docs/en/memory`) as reference for `@<abs-path>` instruction injection
- **Phase A:** Pydantic v2 + tomllib (read) + tomli-w (write) + Pydantic patterns (`Discriminator`, `Field(default_factory=...)`, `strict=True`) settled
- **Phase A:** `mcp.server.lowlevel.Server` choice (not FastMCP) for `experimental_capabilities` access
- **Phase B:** Option B command-path hook ownership pattern documented in Topic 2 plan section
- **Phase F:** SDK-client-per-plugin aggregator pattern documented; tool-name prefix `${plugin_name}_${tool_name}` matching CC's `mcp__<server>__<tool>` convention
- **Phase D:** Sentinel multi-role 5-row cross-reference table only; no re-litigation
- **Phase H:** universal template + Launch Context block + user prompt (Kyle Note #2 three-layer) ; HARD Hermes dep (Kyle Note #5) ; stalled-event-once-per-transition (Kyle Note #1) ; parent_agent_id inferred from header (Kyle Note #3) ; Crew/Crewmate persistence v2 (Kyle Note #4)
- **All phases:** Strategy 1 doctrine — no pytest in worker scope; CI-only
- **All phases:** Sonnet workers; opus for review/management

---

## Phase 4 status

**Phase 4 PASS.** Phase structure complete; integration surfaces and danger files identified; per-phase time-budgets sized; critical-path Gantt sketched; v1.5 standalone-fallback recommended (Option B) with concrete trigger criteria.

Ready for Phase 5 (Section Writing) — **this is the recommended Arranger session-split point per skill mandate**. Context-wise: current session is high; Phase 5 produces the final plan markdown (Tier 2 hybrid format) at `docs/plans/designs/argus-plan.md`. The journal preserves all Phase 1–4 state.

**Recommendation:** session-split before Phase 5. Fresh session resumes Phase 5 with:
- This deliverable + arranger journal + design doc as inputs
- 8-phase plan structure already settled
- All decisions journaled with `Strength` markers

If you'd prefer to push through to Phase 5 in this session despite context pressure, say so. Otherwise: ack Phase 4 PASS + I'll write a session-split handoff and stop for the fresh-Phase-5 launch.