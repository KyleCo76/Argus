# Argus — tmux + Claude Code Session Orchestrator (MCP)

**Status:** Design (Dramaturg complete; ready for Arranger plan)
**Author:** Kyle (with Dramaturg-Claude collaboration, 2026-05-14 → 2026-05-16)
**Predecessor brainstorm:** `~/Projects/ideas/kyle/argus-tmux-cc-orchestrator.md` (24 decisions, 7 open items — all 7 resolved in this design)
**Decision journal:** `~/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/dramaturg-journal.md`

---

## ⚠️ Top-of-Doc Notes (Read FIRST — Arranger directives)

### Note 0: CEO Review Feedback (2026-05-16 ~02:00 CDT — pre-Arranger, for Kyle discussion)

**Reviewer:** ceo-1 (CEO of the orchestration system). Same usability lens applied as Aletheia review (see `~/Projects/kyle-projects/aletheia/docs/working/2026-05-16-ceo-aletheia-usability-observations.md`). Items below are CEO-review-stage notes; Kyle is the decision authority on each. Discuss before Arranger dispatch.

#### Incorporation status (2026-05-16, post-CEO-review Dramaturg pass)

Per Kyle's direction, all 10 CEO review items below were incorporated into the design doc via surgical edits. The full CEO context (the *why* reasoning) is preserved verbatim in items A–J below; this table maps each item to where the incorporation landed.

| Item | Subject | Incorporated in |
|---|---|---|
| **A** | Hermes wake-pump v5 answers Open Q6 + Topic 7 deferred investigation | (1) Topic 7 §"REJECTED in v1" — renamed to "mechanism now known — resolved 2026-05-16"; (2) v2 §"Argus-native input-injection" — section retitled "resolved 2026-05-16 — inherited via Hermes-as-plugin migration"; (3) Arranger Notes Open Q6 — struck through with RESOLVED 2026-05-16 reference |
| **B** | Dual-hook coexistence period (v1 ship → v2 migration) not documented | Deployment & Migration → new "Dual-hook coexistence period" sub-section |
| **C** | Sentinel has multiple roles with independent retirement gates | Deployment & Migration → "Sentinel coexistence + handoff" — added 5-row multi-role retirement table cross-referencing Hermes wake-pump v5 §11 |
| **D** | `@<absolute_path>` instruction injection assumes CC behavior — verify empirically | Arranger Notes → Open Questions #10 (with three alternative mechanisms listed) |
| **E** | Token env var (`X-Argus-Token`) lifecycle needs more detail | Architecture → "Session identity" — added "Token env var lifecycle" sub-section covering set / persistence / resume / rotation / leakage protection |
| **F** | Path correction — Errand instructions location missing `kyle-projects/` segment | Global replace; all references to `/home/claude/Projects/argus/instructions/errand-instructions.md` now read `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` |
| **G** | OOM cascade is a separate failure class Argus doesn't catch | Goals → Goal #4 — added OOM-cascade caveat with pytest-stub cross-reference |
| **H** | 8 memories Arranger should read | Arranger Notes → new "Arranger input memories (read before planning)" sub-section listing all 8 memories |
| **I** | Architectural convergence — Hermes wake-pump foreshadows Argus plugin model | v2 → "Hermes-as-plugin migration" — added "Architectural convergence note (2026-05-16)" |
| **J** | Aletheia usability observations parallel doc — apply same lens to Argus | Arranger Notes → new "Usability lens — Aletheia parallel observations" sub-section |

**HTML render note:** the rendered HTML at `~/Projects/html-docs/argus-design.html` is from the pre-CEO-review markdown (significant-drift per fidelity report; see `argus-design-fidelity-report.md`). The markdown is canonical. HTML re-render skipped per Kyle's direction.

**A. Hermes wake-pump v5 (TONIGHT) is the answer to Open Question 6 + Topic 7 deferred investigation**
- Open Q6 asks Arranger to "investigate Hermes' graceful input-injection mechanism" for v2 `inject_input` decision.
- That mechanism is now KNOWN — shipped tonight as Hermes wake-pump v5: CC-proprietary `notifications/claude/channel` MCP extension (3-layer: external channel notification + PreToolUse summary re-inject + Stop hook self-wake). Design doc: `~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`.
- **Argus v2 doesn't reinvent — it inherits.** When Hermes migrates to Argus plugin form (v2 §"Hermes-as-plugin migration"), the channel mechanism + summary re-inject + self-wake pattern come with it. Argus plugins gain access to `inject_input`-equivalent capability natively via Hermes plugin's channel-notification capability.
- **Action:** Topic 7's "REJECTED in v1" note + Open Q6 should reference the wake-pump v5 design as the canonical answer for v2 input-injection. No fresh investigation needed.

**B. Existing hooks coexistence period (v1 ship → v2 Hermes migration)**
- Tonight I installed Hermes hooks on CEO + PM-Aletheia (`PreToolUse`/`PostToolUse` calling `orchestrator.hooks.hermes_hook`). NOT `argus-` prefixed.
- Argus v1 §Topic 2 says "Only entries with the `argus-` prefix are touched by Argus — user-defined hooks (any other name) are untouched." Good — existing Hermes hooks survive.
- **Gap:** the design doesn't discuss the DUAL-HOOKS PERIOD between Argus v1 ship and Hermes-as-plugin v2 migration. During this window: existing Hermes hooks + Argus' new `argus-*` hooks both fire on every tool call. Cost is small (two hook invocations per call) but observability-wise it's worth documenting: which hook owns which state field? Disagreement handling? Suggest a §"Dual-hook coexistence period" note in v1 §Topic 2 or in §"Deployment & Migration."

**C. Sentinel retirement coordination — multiple roles, different retirement gates**
- Argus v1 §"Sentinel coexistence + handoff" says CEO retires Sentinel's stalled-pattern-detector after v1 stabilizes ≥1 week.
- Hermes wake-pump v5 design §11 says Sentinel #SEND-KEYS force-send retires after 7-day battle-test (99% WAKE_ACK rate, 0 ESCALATION, 0 FALLBACK_FIRE, multi-project coverage).
- **Sentinel has MULTIPLE roles.** Each retirement is independent. The Argus design covers one; Hermes v5 covers another. Worth a small table in Argus design + cross-reference: "Sentinel role: stalled-pattern-detector → retires when Argus v1 + ≥1 week stable | Sentinel role: #SEND-KEYS force-send → retires per Hermes v5 §11 | Sentinel role: permission-prompt + crashed-shell-on-foundation-paths → PERMANENT (per Argus design + Hermes v5)."

**D. `@<absolute_path>` instruction injection — assumes CC behavior; verify empirically**
- Errand plugin (v1.5) §"Instruction injection" claims `@/path/to/file` prefix "forces CC to ingest the FULL file into context, preventing spot-reading by lazy or context-conscious errand workers."
- **This assumption is UNVERIFIED.** CC's spot-reading vs full-ingest behavior on `@`-prefixed paths is not documented in the design. Phase 8 worker should verify empirically BEFORE committing to this as the load-bearing mechanism.
- If `@`-prefix doesn't reliably force full-read: alternative mechanisms include (a) pre-pending file contents directly into prompt, (b) using a tool-call that reads the file as its first action, (c) injecting via the channel notification with content set to instructions.

**E. Token env var lifecycle (`X-Argus-Token`)**
- §"Session identity" says token is in `.mcp.json` header as `${ARGUS_SESSION_TOKEN}`, "stored in a tmpfile readable only by the session's process."
- **Operational concerns**: How is the env var set for the session? Launch script sets it before `exec claude`? Survives session resume (--resume)? Token rotation policy?
- Suggest §1.1 or §Session identity get expanded with: env var set by launch tool; persists per session; rotation via `argus-ctl rotate-session-token <agent_id>` for compromise recovery; --resume gets new token (token is per-process not per-conversation).

**F. Path correction — Errand instructions location**
- §"Instruction injection via @<absolute_path>" references `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md`.
- Actual project path is `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` (the `kyle-projects/` segment is missing in the design).
- Minor; Arranger will catch but noting for accuracy.

**G. Failure-class distinction — Argus solves ONE class; the other (OOM cascade) needs separate fix**
- Goal #4: "Catch the post-tool-error idle drop" — stalled detection via hook correlation. ✓ Argus' stalled-state covers this.
- BUT: tonight's PM-Hermes failure (2026-05-16 23:38 CDT) was a different class: OOM cascade via Agent-tool cgroup-share. Worker ran pytest locally → OOM-killed entire tmux-spawn cgroup → both worker AND PM-Hermes dead. Argus would see "session vanished" not "session stalled."
- That class needed a different fix: structural pytest enforcement (shipped tonight as `~/.local/bin/pytest` stub; docs at `~/Projects/system-changes/2026-05-16-pytest-local-execution-prevention.md`).
- **Action:** Argus design Goal #4 + §"Stalled-detection thresholds" could note: "Argus catches stalled (healthy-but-stuck) sessions. OOM-cascade (worker resource exhaustion → cgroup-share kill) is a separate failure class addressed structurally via the pytest stub + Strategy 1 doctrine; Argus does not prevent these but will observe the resulting session-vanished state."

**H. Memory references for Arranger's input set**
- 8 memories captured during tonight's wake-pump arc are directly relevant context for Argus development. Arranger should read:
  - `feedback_wake_pump_design_intent.md` — Kyle's wake-pump design intent (3+ projects depend; system primitive)
  - `feedback_silent_hook_drain_pattern.md` — silent-drop failure mode the v5 design solves
  - `feedback_user_prompt_submit_hook_no_fire_send_keys.md` — empirical CC hook firing behavior (relevant for Argus' `argus-user-prompt-submit` hook)
  - `feedback_sentinel_is_ceo_delivery_watcher.md` — Sentinel's current role (Argus coordinates with)
  - `feedback_pytest_structural_enforcement.md` — Strategy 1 lesson (Argus' worker briefs should cite)
  - `feedback_ceo_resume_not_fresh_doctrine.md` — CEO continuity discipline (Argus launch tools should preserve)
  - `project_anthropic_subagent_policy_argus_dependency.md` — THE forcing function for Argus v1.5 timing
  - Earlier: `project_agent_tool_cgroup_share.md` — the OOM root cause Argus' workforce subsystem inherits awareness of

**I. Architectural convergence — Hermes' wake-pump pattern foreshadows Argus plugin model**
- Hermes wake-pump v5 uses: experimental MCP capability declaration + notification push + Stop hook ack + per-session control socket. This IS exactly the kind of capability Argus' plugin architecture would have natively expressed (extension point "F. Hook injection into managed CC sessions" + ZMQ control plane for plugin notifications).
- Good signal that Hermes-as-plugin (v2 migration) is architecturally clean — the patterns Hermes evolved organically (wake-pump v5) ARE the patterns Argus formalizes. Migration should be conceptually smooth.

**J. Aletheia usability observations — parallel doc**
- Sister review: `~/Projects/kyle-projects/aletheia/docs/working/2026-05-16-ceo-aletheia-usability-observations.md`
- 12 friction items prioritized; relevant because Argus' design pattern of "rich queryable state via MCP resources" is the OPPOSITE of Aletheia's current friction around `claim` + `entry_id` + handoff peek-vs-consume. Argus' design can avoid the Aletheia ergonomics traps if Arranger applies usability lens during Phase 2 implementation.

---

### Note 0b: Phase 6 Kyle HTML Review Notes (2026-05-16 ~07:12 CDT — post-CEO-incorporation, pre-Phase-7/8)

**Reviewer:** Kyle, via Dramaturg HTML kit (after CEO review items A–J were incorporated). All 5 notes were "approved with notes" — meaning Kyle approved the design overall AND requested the tactical refinements below. Incorporated by Dramaturg-Claude on the same date.

#### Notes (verbatim from HTML notes-sidebar export)

**#1 (v1, stalled detection) — quoting "emits event only":** *"Must not spam, send once."*

**#2 (v1, errand-instructions.md content):** *"Should be a single standard template per type (errand/crew/etc). Template should use language like 'Your parent ID is provided in your initial instructions' or however we can inject that launch-specific data. Multiple sessions may be running in a given directory and the template needs to be universal with the launch instructions tailored."*

**#3 (v2, parent_agent_id) — quoting "parent_agent_id":** *"This is the calling session's ID? Can we not infer this to make the tool call simpler?"*

**#4 (v2, Crew/Crewmate reuse of Errand machinery) — quoting "(claim model, instruction injection, state tracking)":** *"Persistent, does NOT exit after task completion. Exit is only on tool call or parent exit."*

**#5 (v2, Argus-Native Input-Injection):** *"Alternative approach — Require Hermes plugin for Hermes-needed functions. I'm ok with having Hermes as a tight 'dependency' for Argus, limits Argus functionality if not installed."*

#### Incorporation status

| Note | Subject | Incorporated in |
|---|---|---|
| **#1** | Stalled event emits once, not spam | Lifecycle primitives → Stalled detection section: added `last_stalled_event_at` per-session registry tracking; event re-fires only on stall-transition (requires intermediate state change). Same discipline applied to `interactive_blocked` + `state_diverged`. |
| **#2** | errand-instructions.md = universal template; launch-specific data injected separately | v1.5 §"Instruction injection" rewritten as **three-layer composition**: Layer 1 = `@`-prefix static template, Layer 2 = `=== ARGUS LAUNCH CONTEXT ===` block with parent_agent_id/errand_id/dispatched_at, Layer 3 = user prompt. Template content sketch revised to reference Launch Context block instead of hardcoding `<PARENT_AGENT_ID>`. |
| **#3** | parent_agent_id inferred from caller (X-Argus-Agent-Id header) | v1.5 §"Surface" → `dispatch_errand(prompt, extra_args?)` (parent inferred). Added new "General principle: infer caller identity wherever possible" sub-section enumerating which tools infer vs. keep explicit parent_agent_id (with caller-default for tools that retain it). Dispatch flow updated to reflect the header-based inference. |
| **#4** | Crewmate persistence — no auto-close | v2 §"Crew / Crewmate" updated with explicit **persistence contract**: Crewmates do NOT auto-close on idle/completion; exit only via `kill_crewmate` / `kill_crew` tool call or parent-exit cascade. `clear_crewmate` is the "reuse on new task" mechanism. Reuses Errand's machinery EXCEPT close-on-idle (Errand-specific). |
| **#5** | Hermes as required plugin dependency for input-injection (not Argus-native ever) | v2 §"Argus-native input-injection" renamed to **"Input-injection: Hermes plugin is REQUIRED for this capability"**. Argus core does NOT ship input-injection at any version. Plugins needing it declare `dependencies.required = ["hermes"]`. Documented as Kyle's "tight dependency" framing — subset of plugin features (incl. workforce close-on-idle Signal B) become unavailable if Hermes isn't installed. |

---

### Note 1: Shell support is shell-agnostic, NOT bash-only
Kyle uses **zsh**, not bash. This document uses the word "bash" in several places (especially the bash-exec-wrapper section) but the actual support requirement is **common POSIX shells (bash, zsh)**, not bash specifically. The design patterns (sentinel-bracketed output capture via `tmux pipe-pane`, explicit `$PWD` / `env` echo for state tracking, `echo $?` for exit code) all work in bash AND zsh because they use POSIX-compatible constructs. Fish shell support deferred to v2 if needed (different syntax).

**Arranger should:** treat "bash" terminology in this design as shorthand for "user's shell (POSIX-compatible: bash or zsh)"; verify the exec pane implementation works in zsh as the primary target; document fish as a deferred concern.

### Note 2: This design was reviewed via Dramaturg HTML Kit
Phase 6 (review) used the HTML render kit at `~/Projects/kyle-projects/skills-work/elevated-stage/dramaturg/docs/working/html-upgrade/`. Reviewer feedback may reference HTML tab navigation (Overview / Phased Roadmap / V1 / V2 / V3+ / Arranger Notes / Journal) which maps to the corresponding sections of this markdown.

---

## Goals

Argus exists to give the CEO/PM/TL orchestration system **structured determinism** in tmux + Claude Code session management. Today, the system's primary sessions (CEO, PMs, TLs, the Security Guard) behave like sysadmins — they `tmux capture-pane`, regex against ANSI-polluted scrollback, remember which sessions exist by name, and babysit launch scripts when focus is stolen or input gets stuck. The friction is constant and the failure modes are subtle (the 2026-05-13 PM-Hermes incident exposed the **post-tool-error idle drop** — a healthy-but-not-progressing session that's invisible to every existing monitoring layer: Hermes heartbeat green, tmux pane shows `claude` running, `ps -t pane_tty` confirms CC is foreground, only signal is *behavioral*).

The goals, in priority order:

1. **Replace pane-parsing with typed JSON state.** When the CEO wants to know "what is PM-Hermes doing right now?", the answer should come from a queryable MCP resource (`mcp://sessions/pm-hermes`) with a typed record (`{state: "processing", current_tool: "send_message", last_seen_at: ..., last_tool_result: ...}`), not from running `tmux capture-pane -p | grep ...` and squinting at terminal output.

2. **Replace tool-output parsing with structured command results.** When a managed session runs a shell command, the output should arrive as `{stdout, stderr, exit_code, duration, command_id, background_pids?}` — durable, searchable, async-pollable — not as raw text mixed with prompt noise. Coexists with CC's built-in Bash tool; this is the *richer* surface for cases where structure matters.

3. **Solve the CEO-crash-orphan problem.** Today, if the CEO crashes hard with no clean release, the orchestration system has no safe way to recover — there's nothing preventing a second session from claiming primary and stepping on the dead-but-still-locked state. Argus provides a primary-lock with TTL'd heartbeat and a cryptographic break-glass admin CLI for emergency release.

4. **Catch the post-tool-error idle drop.** First-class **stalled** session state, detected via correlation (Stop hook fired + ≥1 in-progress task + not blocked-on-user + no follow-up tool call within role-configurable threshold). Emits forensic snapshots on stall. Argus surfaces signals; supervisors decide recovery policy. **Caveat:** Argus catches *stalled* (healthy-but-stuck) sessions. OOM-cascade (worker resource exhaustion → cgroup-share kill → vanished sessions) is a SEPARATE failure class addressed structurally via the pytest local-execution-prevention stub at `~/.local/bin/pytest` (docs: `~/Projects/system-changes/2026-05-16-pytest-local-execution-prevention.md`). Argus observes the resulting *session vanished* state but does not prevent the cgroup kill itself.

5. **Universal pane visibility within claimed sessions.** Argus tracks every pane/window in claimed tmux sessions — Argus-managed CC sessions get full semantic state, non-Argus bash panes get `present:user-interactive`, non-Argus CC sessions get `present:rogue` with direct-notify to CEO (security signal for unauthorized PM/TL launches). Kyle's personal tmux sessions stay invisible (unclaimed).

6. **Replace Claude Code's Agent tool.** Driven by the 2026-05-15 Anthropic announcement that the CC Agent tool will move to API per-token billing. Argus' v1.5 workforce subsystem (Errand plugin) spawns full CC sessions in hidden per-parent tmux sessions instead, replacing the API-billed subagents with structured spawning + auto-close-on-idle.

7. **Be an extensible platform, not a monolith.** First-class plugin architecture from v1, with multiple plugin types in mind (workforce, future Crew, ralph-loop replacement, bash output parsing, registry hook handlers, Hermes-as-plugin migration target). Argus core is minimal; extensions add capability.

**Anti-goals (explicitly NOT in scope):** Argus is NOT a Hermes/Sentinel/Aletheia replacement; NOT a registry (v3-gated); NOT a generic terminal abstraction (tmux-only); NOT a CI/PR automation tool; NOT a multi-host coordinator (single-machine only); NOT an idle-watchdog (idle is expected behavior in this system).

---

## TL;DR / Overview

Argus is a **systemd-managed Python daemon** that exposes a unified MCP server (HTTP transport on localhost) to all orchestrator-managed CC sessions and acts as the substrate for an extensible plugin platform. It has **six core surfaces** (v1) plus a **first-plugin** (v1.5, Errand workforce subsystem):

| Surface | What it does |
|---|---|
| **Launch wrappers** | Typed MCP tools wrap existing `launch-*.sh` scripts (3 variants: general bash, CC with role enum, system) |
| **Bash exec wrapper** | Stateful per-session exec pane with structured command results, async polling, tail, interactive detection, background process tracking |
| **State observation** | Hybrid hook-based (semantic) + `ps -t pane_tty`-based (liveness) state with universal pane tracking within claimed tmux sessions |
| **Lifecycle management** | close/interrupt/compact + primary-lock with heartbeat + break-glass + stalled-detection-with-autopsy + yield/reclaim ("Take the Wheel") |
| **Cross-session access control** | Parent→child transitive (CEO sees down whole tree) + peer-read at same level; errands excluded from peer-read |
| **First-class plugin architecture** | Dual-plane sub-process plugins (ZeroMQ control plane + standard MCP tooling plane); manifest-driven; sandboxed per-plugin SQLite |

The first plugin (v1.5, ships fast-follow):

| Surface | What it does |
|---|---|
| **Workforce (Errand)** | `dispatch_errand(prompt, parent)` spawns a full CC session in a per-parent hidden tmux session; auto-closes on idle-after-completion; instructions injected via @-prefix first-fire hook; replaces CC's Agent tool to avoid per-token API billing |

**The biggest architectural win:** zero per-session wrapper processes. Each CC session points its `.mcp.json` directly at Argus' HTTP endpoint with `X-Argus-Agent-Id` + `X-Argus-Token` headers. The current Hermes per-session sidecar pattern disappears once Hermes migrates to v2 plugin form.

---

## Phased Roadmap

```
v1     ─────►  v1.5   ─────►  v2          ─────►  v3 (gated)
[Argus  ]      [Errand ]      [Hermes-as- ]      [Registry  ]
[ core  ]      [plugin ]      [ plugin    ]      [absorption]
                              [+ Crew/Mate]
                              [+ potential]
                              [ Argus-    ]
                              [ native    ]
                              [ input-inj]
```

| Phase | What ships | Driver |
|---|---|---|
| **v1** | Argus core daemon (6 surfaces above) | Foundational lens + extensible platform |
| **v1.5** | Workforce subsystem (Errand plugin only) | Urgent: replace CC's Agent tool before API billing pain bites |
| **v2** | Hermes-as-plugin migration (sidecars deprecate); Crew/Crewmate (named multi-member teams); potential Argus-native input-injection (gated on Hermes investigation) | Consolidation + multi-member workforce |
| **v3 (gated)** | Registry absorption from Hermes (per brainstorm D13) | ONLY if Hermes simplification efforts land separately |

**Scope discipline:** v1 is materially bigger than the original brainstorm's "1-3 days" estimate because the plugin architecture is now first-class (multiple plugin types in mind beyond workforce). v1.5 is fast-follow to relieve billing pain. v2 is its own substantial design cycle. v3 stays gated.

---

## Architecture

### Dual-Plane Sub-process Architecture

Argus runs as a single daemon process. Plugins run as separate sub-processes Argus supervises. Communication splits across two planes because no single protocol handles both LLM-tool calls and host-plugin lifecycle cleanly:

```
                ┌─────────────────────────────────────────┐
                │   Argus Daemon (Python, systemd)        │
                │                                          │
                │   ┌─────────────┐  ┌──────────────────┐ │
                │   │ asyncio loop│  │ Threaded         │ │
                │   │ (HTTP MCP   │  │ Process          │ │
                │   │  + ZMQ ctrl)│  │ Supervisor       │ │
                │   └─────────────┘  └──────────────────┘ │
                │                                          │
                │   Argus core SQLite (WAL)               │
                │   - registry (sessions, claims)          │
                │   - session state records                │
                │   - autopsy / lifecycle log              │
                │   - permission cache                     │
                └────┬───────────────────────────┬────────┘
                     │                           │
        HTTP (single endpoint,                   ZMQ Unix Domain Sockets
        localhost; X-Argus-Agent-Id +            (control plane: lifecycle,
         X-Argus-Token headers)                  events pub/sub, middleware
                     │                           req/rep, hook injection)
                     │                           │
   ┌─────────────────┼────────────────┐  ┌───────┼──────────────────┐
   │                 │                │  │       │                   │
┌──▼──┐  ┌──▼──┐  ┌──▼──┐  ┌──▼──┐  │  ┌──▼─────────────┐  ┌──▼──────────────┐
│ CEO │  │PM-A │  │PM-B │  │Errand│  │  │ Plugin: Work-  │  │ Plugin: Hermes  │
│ CC  │  │ CC  │  │ CC  │  │  CC  │  │  │ force (v1.5,   │  │ (v2 migration   │
│sess │  │sess │  │sess │  │ sess │  │  │ Python; runs   │  │ target — Rust;  │
└──┬──┘  └──┬──┘  └──┬──┘  └──┬───┘  │  │ its own MCP    │  │ runs its own    │
   │        │        │        │      │  │ server stdio;  │  │ MCP server +    │
   │  injected hooks │        │      │  │ per-plugin     │  │ ZMQ on existing │
   │  POST events to │        │      │  │ SQLite WAL)    │  │ Hermes socket)  │
   │  /hooks/event   │        │      │  └────────────────┘  └─────────────────┘
   │                                  │
   └──── tmux (claimed sessions only) ┘
                  │
        Claim list in SQLite;
        root claim at CEO launch;
        Argus-spawned sessions auto-claim;
        unclaimed sessions invisible
        (Kyle's personal tmux work)
```

**Control plane (ZeroMQ over Unix Domain Sockets):** plugin lifecycle (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN), events (SUBSCRIBE_EVENT / EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER / MIDDLEWARE_INVOKE / MIDDLEWARE_REPLY). ZeroMQ chosen for three overdetermined reasons: (1) Hermes already speaks it natively — Hermes-as-plugin migration becomes a thin adapter, not a rewrite; (2) pub/sub maps perfectly onto event broadcasting; (3) req/rep maps perfectly onto middleware interception. Payload schema = JSON validated by Pydantic (Python) / Serde (Rust).

**Tooling plane (standard MCP):** plugin tool/resource registration. Each plugin runs its own MCP server. Argus aggregates plugin capabilities and exposes them as part of its unified MCP surface to CC. Argus acts as a **shallow-inspecting router**: parses JSON-RPC envelope only (method + tool name), validates against cross-session permission model, forwards raw payload bytes to plugin's MCP server (avoids "aggregator bottleneck" trap).

**Process supervisor:** runs in dedicated OS thread (separate from asyncio event loop) — owns `waitpid`, heartbeat tracking, SIGKILL authority. Linux `pdeathsig` (`PR_SET_PDEATHSIG`) on plugin spawn prevents zombie plugins if Argus is OOM-killed. Hot-reload: SIGTERM → plugin enters drain state → new plugin spawn → health-check pass → route swap → flush queued requests. SIGKILL after drain timeout (default 5s).

**Session identity (NO per-session wrappers):** Each CC session's `.mcp.json` points to Argus' HTTP endpoint:
```json
{
  "mcpServers": {
    "argus": {
      "type": "http",
      "url": "http://localhost:<port>/mcp",
      "headers": {
        "X-Argus-Agent-Id": "ceo-1",
        "X-Argus-Token": "${ARGUS_SESSION_TOKEN}"
      }
    }
  }
}
```
The `.mcp.json` is written by Argus' launch tool at session-spawn time (the launch tool already does this; just adds the headers). Token is per-session, ephemeral, stored in a tmpfile readable only by the session's process. CC's MCP client opens an HTTP connection directly to Argus — no sidecar, no bridge.

**Token env var lifecycle:**
- **Set:** Argus' launch tool generates token, writes to per-session tmpfile, exports `ARGUS_SESSION_TOKEN=<value>` in environment, then `exec claude` (so CC inherits the env var via process spawn).
- **Persistence:** token is per-process (per OS pid), not per-conversation. Token persists for the lifetime of that `claude` process.
- **Resume behavior:** `claude --resume <session-id>` spawns a new process → launch tool issues a new token, updates tmpfile, exports new env var. Resume gets a fresh token; conversation history persists across resumes; token is unrelated to conversation state.
- **Rotation:** `argus-ctl rotate-session-token <agent_id>` invalidates the active token and issues a new one — used for compromise recovery. Supervisor expects to restart the affected session shortly after rotation since the running process still has the old token in env (will start failing MCP calls); the rotation event is logged for traceability.
- **Leakage protection:** never logged in plaintext (only sha256-hash in audit log); tmpfile cleaned on session close (D11 process-group kill triggers cleanup hook).

---

## v1 — Argus Core

### 1. Daemon foundation

- **Language:** Python (matches Aletheia ecosystem + Anthropic MCP SDK first-party support; validated via Gemini research consensus)
- **MCP transport to CC:** HTTP on localhost. Single Argus endpoint; session identity via headers (`X-Argus-Agent-Id` + `X-Argus-Token`).
- **Plugin loading model:** Dual-Plane Sub-process Architecture (per Architecture section above)
- **On-disk schema:**
  - Argus core SQLite (in WAL mode, `busy_timeout=5000`): registry tables (sessions, claims, permissions cache), session state records, autopsy log, lifecycle event log, retention buckets per brainstorm D17
  - Per-plugin SQLite (also WAL mode, in plugin's own state dir under `~/.argus/plugins/<name>/state/`) — isolated per Topic 6
- **Process supervision:** dedicated OS thread for `waitpid`, heartbeats, SIGKILL authority; survives asyncio event-loop stalls
- **systemd integration:** Argus runs as `Type=notify`; uses `sd_notify` for ready signaling; plugins are NOT independent systemd services (Argus is their parent/supervisor)
- **Spawn safety:** `asyncio.subprocess` + Linux `pdeathsig` on plugin spawn for orphan prevention

### 2. Hook injection + state observation + claimed-session model

**Hook injection mechanism:** Argus injects hooks into managed CC sessions' `.claude/settings.json` with names prefixed `argus-` (e.g., `argus-pre-tool-use`, `argus-stop`, `argus-tool-post`, `argus-user-prompt-submit`, `argus-notification`, `argus-todo-mirror`). Only entries with the `argus-` prefix are touched by Argus — user-defined hooks (any other name) are untouched. Drift detection scans for missing `argus-` entries and re-injects.

**Hook event POST transport:** hooks POST state events to `http://localhost:<port>/hooks/event` on Argus' main HTTP server. Hook commands are `curl` one-liners with `X-Argus-Token` header for auth.

**Hook event taxonomy:**
- `PreToolUse` → state := `processing`, current_tool := X
- `PostToolUse` → record success/error in last_tool_result; state stays `processing` until Stop or next PreToolUse
- `Stop` → assistant turn ended; trigger stalled-vs-idle decision (D23)
- `UserPromptSubmit` → state := `processing`
- `Notification` → covers AskUserQuestion-pending + permission-prompt states (excluded from stalled classification)
- `TodoWrite` (captured via PreToolUse/PostToolUse) → Argus mirrors task-list state (input to stalled detection)

**Layered source-of-truth (resolves brainstorm hybrid detection):**
- `ps -t pane_tty` authoritative for **liveness** (alive / dead / zombie)
- Hooks authoritative for **semantic state** (idle / processing / current_tool / stalled)
- Disagreement >5s → emit `state_diverged` event for primary's awareness (configurable threshold per D17)

**Claimed-session model (supersedes brainstorm D8 isolated socket):**
- Argus tracks panes/windows ONLY inside claimed tmux sessions
- Root claim happens at CEO launch (the tmux session CEO is launched into is claimed)
- Argus-spawned tmux sessions auto-claim (via `launch_session(new_tmux_session=true)` or `SPAWN_TMUX_SESSION` plugin RPC)
- Manual claim/release via `argus-ctl claim-session <name>` / `argus-ctl release-session <name>`
- Unclaimed sessions are completely invisible — Argus doesn't enumerate them
- SQLite-persisted claim list; daemon restart preserves claims
- Vanished claimed session (Kyle closed it) → tracked panes marked `vanished`; claim removed; NOT auto-reclaimed if name reappears (treated as new unclaimed)
- Optional `ignored_session_patterns` config in `argus.toml` for belt-and-suspenders (refuses claim on matching session names)
- **Accepted gap:** a managed CC session calling `tmux new-session -s rogue` from its own pane creates an unclaimed session Argus can't see. No tool exposed for managed sessions to auto-claim arbitrary tmux. Future v2 mitigation could be enumerate-and-warn-without-claim.

**Universal pane classification within claimed sessions:**
- Argus-managed CC sessions: full semantic state per hook + ps observation
- Non-Argus bash panes (`bash`/`zsh`/`fish`/`sh`): `present:user-interactive` — expected behavior, no flag
- Non-Argus CC sessions (`claude`, `node.*claude`): `present:rogue` → direct-notify CEO → CEO decides close-relaunch or leave-standing. Security signal for unauthorized PM/TL launches.
- Pattern lists configurable per D17

**Daemon restart reconciliation:** on startup, Argus loads SQLite registry, walks known sessions, re-runs `ps -t pane_tty` + liveness checks, sets semantic states to `unknown` until next hook arrives, emits `daemon_restarted` event so primary knows there's a brief state-blind window.

### 3. Bash exec wrapper

Tool surface:
- `run_command(directory, command, timeout?)` — synchronous; returns `{stdout, stderr, exit_code, duration, command_id, background_pids?, output_truncated?}` when complete
- `start_command(directory, command, timeout?)` — async; returns `{command_id}` immediately; result via polling
- `cancel_command(command_id)` — SIGTERM → SIGKILL after 5s (configurable)
- `reset_exec_pane(agent_id)` — clean-slate the exec pane (env/PWD reset to defaults)
- `tail_command(command_id, last_n)` — in-flight output tail (Phase 3 addition)

Resources:
- `mcp://commands/{command_id}/result` — async command result
- `mcp://commands/{command_id}/tail?last_n=N` — in-flight output tail
- `mcp://commands/{command_id}/full_output` — full output (post-truncation)
- `mcp://sessions/{agent_id}/exec_pane` — exec pane state (PWD, env hash, last_command)
- `mcp://sessions/{agent_id}/background_procs` — active background processes from `&`-suffixed commands

Design-level patterns (Arranger picks implementation specifics):
1. **Lazy exec pane spawn** — created on first `run_command`; persists for session lifetime
2. **Serial command queueing per session** — concurrent calls against same session's exec pane are queued (bash isn't safely concurrent within a single instance)
3. **Sentinel-bracketed output capture via `tmux pipe-pane`** — pre/post sentinel markers around each command; pipe-pane streams to per-command file; Argus extracts bracketed region. Pattern proven by bnomei/tmux-mcp.
4. **PWD/env tracking: explicit echo after each command** — appends `printf "__ARGUS_PWD=%s\n" "$PWD"; printf "__ARGUS_ENVHASH=%s\n" "$(env | sha256sum)"`. Portable across bash and zsh.
5. **Interactive detection: config-driven pattern + threshold** — pattern list (`Password:`, `[y/N]`, `(continue)`, `Enter passphrase`, `[Y/n]`) + default 15s no-output threshold. Both configurable per D17. Emits `interactive_blocked` event with `probable_cause`; **NO auto-recovery** (supervisor decides input/Ctrl-C/kill).
6. **Signal escalation:** `cancel_command` → SIGTERM → SIGKILL after 5s; `interrupt_session` → Ctrl+C to the *CC pane* (not exec pane — that's `cancel_command`'s job); `close_session` uses D11 process-group kill (wipes exec pane + background procs)
7. **Output truncation: default 500 lines** with `output_truncated: true, total_lines: <n>` indicator; full output accessible via `tail_command` or `mcp://commands/{id}/full_output`

**Stateful exec pane contract:** the dedicated exec pane is explicitly stateful. PWD/env/exported vars persist across commands in the same pane. `reset_exec_pane` gives the supervisor a clean-slate option when env pollution is detected. Argus tracks PWD/env delta as part of session state (queryable via the exec_pane resource).

**Background process tracking:** when `run_command` returns with `exit_code: 0` but background processes exist in the exec pane (detected via `pgrep --parent` or `jobs -l`), Argus captures `background_pids: [...]` on the command result. Exposed as the background_procs resource. On `close_session`, D11 process-group kill wipes them.

**Coexistence with CC's built-in Bash tool:** Argus' wrapper does NOT replace CC's Bash tool. Each tool has a clear best-use:
- CC's Bash: quick local exec in the current session's environment (no Argus involvement; fastest)
- Argus' wrapper: structured/durable/searchable/async output, audit trail, cross-pane execution, background process tracking

### 4. Lifecycle primitives

Tool surface:
- `close_session(agent_id, graceful=true)` — `/exit` (for CC) or exit signal (for bash) → 10s wait → process-group kill (D11) if still alive
- `interrupt_session(agent_id)` — Ctrl+C to the session's CC pane
- `compact_session(agent_id)` — sends `/compact` via send-keys to the target pane; works for any session (primary, child, errand)
- `yield_session(agent_id, reason)` — primary-only; pauses hook ingestion; marks state `yielded_to_operator`; injects info banner via send-keys; emits `session_yielded` event
- `argus_heartbeat()` — called by primary every 10s (configurable); payload `{agent_id, ts, sequence_no, last_hook_event_id?}`
- `argus-ctl release-primary --token <X>` — break-glass primary release (admin CLI, not MCP)
- `argus-ctl reclaim-session <agent_id>` — break-glass session reclaim after yield

Resources:
- `mcp://sessions/{agent_id}` — full session state record
- `mcp://sessions/{agent_id}/stalled-snapshots/{snapshot_id}` — forensic snapshot on stall
- `mcp://primary` — current primary holder + TTL info
- `mcp://lifecycle/log` — recent lifecycle events (queryable, poll-based; brainstorm D21)

**Primary-lock heartbeat:**
- Primary calls `argus_heartbeat()` every 10s (configurable per D17)
- TTL = 30s (3 missed heartbeats → eligible for auto-release)
- On take-over attempt by another session: Argus runs final liveness check (`ps -t pane_tty` for primary's CC pane) before releasing — defense-in-depth
- Heartbeat payload includes `sequence_no` (replay detection) + `last_hook_event_id` (correlation between primary liveness and session activity)

**Break-glass token:**
- Cryptographically random (≥32 bytes); generated at install (`argus-ctl init`) or rotation (`argus-ctl rotate-break-glass-token`)
- Stored sha256-hashed in Argus SQLite; plaintext in `/etc/argus/break-glass.token` (mode 0400 owned by root or argus-admin group)
- Never logged. Rotation invalidates old token immediately.
- Pattern: Kubernetes `system:masters` equivalent

**Stalled-detection thresholds (resolves brainstorm Open Item 7):**
- PM = TL = Specialist = Worker = 60s default (after Stop + in-progress tasks + not blocked-on-user)
- Errand = N/A (uses workforce-plugin close-on-idle instead)
- CEO = off (defaults to idle per brainstorm D23 — CEO is interactive with Kyle)
- Globally configurable + per-role overridable + per-session overridable (via Aletheia status field)
- Tuning visibility in `mcp://lifecycle/log` so primary can spot false-positives and tune

**Autopsy snapshot on stall (per Phase 3 enrichment):**
- Last ~200 lines from `tmux capture-pane -p -S -200 -t <pane>`
- `last_tool_result` + `current_tool` (if any)
- Pending TodoWrite mirror state
- Last ~10 hook events
- `detected_at` + `snapshot_id`
- Written to `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json`
- **Argus does NOT auto-recover stalled sessions** (per D24) — emits event only; supervisor decides intervention. Snapshot exists so supervisor has data for the decision.
- **Event emits ONCE per stall transition — no spam.** Argus tracks `last_stalled_event_at` per session in registry. When threshold trips, emit `on_session_stalled` exactly once + create snapshot. Subsequent stalled-threshold-trips while session remains in `stalled` state do NOT re-fire the event. Re-firing requires the session to leave the stalled state first (any new hook event → state transitions to `processing`/`idle` → if it stalls again later, that's a new transition and a new event). Same discipline for `interactive_blocked` and `state_diverged` events.

**Yield/reclaim ("Take the Wheel") semantics:**
- `yield_session(agent_id, reason)`: primary-only auth; state := `yielded_to_operator`; hook POSTs from that session accepted with 200 OK but routed to discard queue (configurable for buffering); info banner via send-keys ("Session yielded to operator. Argus monitoring paused. Reason: <reason>"); `session_yielded` event emitted
- `argus-ctl reclaim-session <agent_id>`: break-glass auth (same token as primary-release — admin operation); resumes hook ingestion; default discards buffered hooks + emits `yield_period_summary` event with duration; re-runs ps -t check; returns to last-known semantic state or `unknown` if mismatched

### 5. Cross-session permission enforcement

Enforcement happens in Argus' shallow-inspection router (front-end of every MCP request):
1. Extract `X-Argus-Agent-Id` from request headers (validated against `X-Argus-Token` to prevent impersonation)
2. Query registry for caller's role + parent_id chain
3. Apply permission rules to requested operation
4. Allow → forward to handler (Argus core or plugin); deny → return MCP error with explicit code + message

**Permission rules:**
- **Read ops** (resources): caller is ancestor of target OR peer of target OR primary
- **Action ops** (modifying tools): caller is ancestor of target OR primary
- **Errand-targeted ops:** caller is direct parent OR primary (errands explicitly excluded from peer-read — they're scratch workforce, not coordination targets)
- **Heartbeat / yield / reclaim / break-glass:** primary-only OR break-glass token

**Transitive parent walking:** registry denormalizes parent_id per session; ancestor check walks chain upward (depth-bounded at 10 for cycle safety); per-request cached.

**Plugin permission inheritance:** plugins NEVER have ambient authority. Every plugin call is on behalf of a specific caller (agent_id flows from CC request through control plane to plugin). Plugin declares `required_relationship` in its registration manifest. Argus enforces BEFORE forwarding the call. Argus signs/seals caller context so plugins can't tamper with it.

**Resource scoping:** `mcp://sessions` returns sessions visible per permission rules. CEO sees all transitively. PMs see self + descendants + peers + their public state. Workers see self + maybe peers. Errands listed only to their direct parent.

**Permission denial:** MCP error with explicit code; clear message ("not authorized: caller `<agent_id>` not ancestor of target `<target_id>`"); audit-logged via D17 retention; available via `mcp://lifecycle/log` for primary review.

### 6. Plugin architecture (core + extension points)

#### Manifest format (`argus-plugin.toml`)

```toml
[plugin]
name = "workforce"
version = "1.0.0"
schema_version = 1

[runtime]
command = ["python", "-m", "argus_workforce"]
control_socket_name = "workforce"        # ZMQ socket on control plane
tooling_mcp_command = "stdio"            # how plugin exposes its MCP server

[capabilities]
tools = ["dispatch_errand", "kill_errand", "compact_errand"]
resources = ["mcp://errands", "mcp://errands/{id}", "mcp://errands/{id}/output"]
events_subscribed = ["message_sent", "session_stalled", "session_close"]
events_published = ["errand_dispatched", "errand_completed", "errand_failed", "errand_auto_closed"]

[dependencies]
required = ["hermes"]
optional = []

[permissions]
required_relationship = "ancestor_of_target | primary"

[hook_contributions]
user_prompt_submit_first_fire = "errand-instruction-injector"

[lifecycle]
priority = 100
restart_policy = "exponential-backoff"
max_restart_per_minute = 5
```

#### Discovery & install
- Plugins live in `~/.argus/plugins/<name>/` (user-scope) or `/usr/local/argus-plugins/<name>/` (system-scope)
- Each plugin dir contains the manifest + plugin code + optional schemas
- CLI: `argus-ctl install-plugin <path-or-url>`, `argus-ctl list-plugins`, `argus-ctl enable-plugin / disable-plugin`, `argus-ctl reload-plugin <name>`, `argus-ctl upgrade-plugin <name> --to <version>` (with `rollback-plugin` for fallback)

#### Lifecycle state machine
```
discovered → pending → spawning → healthy ⇄ draining → dead
                              ↓ ↑
                          failed (exponential backoff: 1s, 2s, 4s, 8s, ... cap 5min)
                              ↓
                          disabled (after max_restart_per_minute exceeded)
```

#### Dependency graph
- `dependencies.required` (hard) and `dependencies.optional` (soft)
- Topological sort on startup; cyclic deps = startup error with cycle path
- Hard deps boot first; dependents wait until requirement is `healthy`
- Soft deps allow degraded operation
- Within same dep level, `lifecycle.priority` (higher = sooner) breaks ties
- Hard-dep failure cascades: dependents skip startup, marked `failed-dep`; admin restart needed

#### Extension points (the 6 plugin categories elicited from Kyle's Phase 4 scoping):

**A. Tool/resource registration** — covered by manifest `capabilities` + plugin's own MCP server + Argus aggregator pattern

**B. Lifecycle event handlers** — plugin subscribes via control-plane `SUBSCRIBE_EVENT`. Argus broadcasts via ZMQ pub/sub. Best-effort fire-and-forget (Argus does NOT block on handler completion). Event taxonomy: `session_start`, `session_close`, `session_stalled`, `session_yielded`, `rogue_found`, `hooks_missing`, `interactive_blocked`, `state_diverged`, `daemon_restarted`, `command_completed`, `errand_*` (workforce-published), `argus_heartbeat_missed`. Event payload includes originating agent_id for permission inheritance.

**C. Behavior modifiers / middleware** — plugin registers via `MIDDLEWARE_REGISTER` declaring intercepted operation (`run_command`, `state_observation`, `hook_event_processing`), pre/post/both, priority. Argus invokes chain synchronously (req/rep). Middleware returns `pass-through` / `modify` / `short-circuit`. Default 1s timeout; timeout → middleware skipped + audit logged.

**D. Tmux session managers** — Argus control-plane methods: `CLAIM_SESSION(name, claimant)`, `SPAWN_TMUX_SESSION(name, claim_by_caller)`, `RELEASE_SESSION(name)`. Plugin claims respect `ignored_session_patterns`. Plugin-owned sessions tagged with `owner_plugin` field in registry; visible per permission rules.

**E. System-integration / replacement** — no special API; plugins compose A+B+C+D. The "replacement" semantic emerges from `dependencies.required` declarations (e.g., workforce depends on hermes). Hermes-as-plugin migration target is the canonical example.

**F. Hook injection into managed CC sessions** — plugin declares hooks in manifest `[hook_contributions]`. Argus aggregates contributions from all enabled plugins when writing `.claude/settings.json` per Topic 2. All contributed hooks use `argus-<plugin_name>-<hook_name>` prefix (preserves Topic 2 invariant). Hook commands invoke plugin's handler via control-plane bridge. Same-event conflicts: both run, ordered by plugin priority.

#### REJECTED in v1 (mechanism now known — resolved 2026-05-16)

**`inject_input` capability** — would let plugins inject content into a session's CC pane via send-keys. Rejected in current form per Kyle's pushback: Hermes has a more graceful approach than send-keys. v1 plugins needing input-injection use Hermes (Category E system-integration pattern).

**Mechanism now known (resolved 2026-05-16):** Hermes wake-pump v5 ships the graceful approach as a CC-proprietary `notifications/claude/channel` MCP extension. 3-layer wake architecture: external channel notification + PreToolUse summary re-inject + Stop hook self-wake. Design at `~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`. **Argus v2 inherits this** via Hermes-as-plugin migration — plugins gain `inject_input`-equivalent capability natively through Hermes plugin's channel-notification capability. No fresh investigation required for v2.

### 7. Hermes integration (v1 — consumer of orchestrator-daemon)

v1 Hermes integration uses the existing Hermes admin socket (no Hermes rewrite required):

- Argus connects to `ipc:///run/orchestrator/admin.ipc` (existing path per current `launch-*.sh` scripts)
- Argus subscribes to Hermes events: `MESSAGE_SENT(msg_id, target, sender, at)`, `MESSAGE_READ(msg_id, read_at)`, `AGENT_REGISTERED`, `AGENT_UNREGISTERED`
- Argus exposes Hermes inbox state as `mcp://sessions/{agent_id}/inbox` resource (per brainstorm D19) with fields `{unread, last_sent_at, last_read_at, recent_msg_ids}`
- v1 Argus does NOT mediate message sending — `send_message` stays a Hermes-native MCP tool from the per-session Hermes sidecar
- **Errand-complete event delivery:** workforce/Errand plugin subscribes to Argus' rebroadcast of Hermes `MESSAGE_SENT` events; filters for `sender=errand + recipient=errand.parent + content matches ^complete:`; match triggers close-on-idle. Defense in depth alongside the Stop-hook-based close-on-idle.

**v1 Argus does NOT expose:**
- `send_message_via_argus` (Hermes owns messaging)
- `inject_input` (rejected per Topic 7)
- `force_wake` (Hermes domain)

**Forward-looking design (v2 — no v1 commitment beyond compatibility):**
- Argus' control-plane RPC schema is designed RICH enough that Hermes' admin commands can map cleanly to v2 plugin form
- Hermes' eventual plugin manifest: no required deps; capabilities tools `["send_message", "schedule_message", ...]`; events_published `["message_sent", "message_read", "agent_registered", ...]`; lifecycle priority 1000 (high — boots before workforce and others)
- Migration path (v2 ship-day): Argus spawns Hermes as plugin child process via plugin manifest; orchestrator-daemon systemd service deprecates; per-session Hermes sidecars deprecate. Sessions launched post-v2 use Argus-only MCP endpoint; existing sessions keep working until relaunched.

---

## v1.5 — Workforce Subsystem (Errand Plugin)

**Driver:** the 2026-05-15 Anthropic announcement that Claude Code's Agent tool will move to API per-token billing. The Errand plugin replaces CC's Agent tool with full CC sessions (NOT `-p` mode — that's the whole point of avoiding API billing) spawned in per-parent hidden tmux sessions.

**Surface:**
- `dispatch_errand(prompt, extra_args?)` — fire-and-forget; returns `{errand_id, agent_id, status: "dispatched"}`. **`parent_agent_id` is inferred from the caller's `X-Argus-Agent-Id` header (validated via `X-Argus-Token` per Topic 1).** Caller doesn't need to pass it.
- `kill_errand(errand_id)` — emergency close
- `compact_errand(errand_id)` — alias of `compact_session` scoped to errand
- `mcp://errands` — list of active errands (parent-only visibility)
- `mcp://errands/{id}` — errand state record + dispatched-prompt-preview
- `mcp://errands/{id}/output` — errand's response/output stream

**General principle: infer caller identity wherever possible.** Any tool where the "actor" is logically the calling session should read `agent_id` from the auth header rather than asking the caller to pass it. Applies to: `dispatch_errand`, `kill_errand` (errand_id implies parent via registry), `compact_session(target_id)` (caller is implicit; permission check happens on target), `argus_heartbeat()` (caller identity is the heartbeat). Tools where the caller and the subject differ (e.g., `launch_cc_session(role, parent_agent_id=?, ...)` where CEO might launch a TL whose parent is a PM) keep an explicit `parent_agent_id` parameter, but it **defaults to caller's agent_id** if omitted.

**Dispatch flow:**
1. Parent calls `dispatch_errand(prompt, extra_args?)`
2. Argus router reads caller's `agent_id` from `X-Argus-Agent-Id` (validated against `X-Argus-Token`) — that's the `parent_agent_id` for this dispatch
3. Permission check: caller (now known) is its own parent_agent_id → always allowed (degenerate case of "caller is parent OR primary")
4. Plugin checks/creates per-parent hidden tmux session (`<parent_agent_id>-errands`, e.g., `ceo-errands`, `pm-aletheia-errands`); auto-claimed by Argus on first dispatch from that parent
5. Plugin spawns CC session in new window of the hidden errands session via Argus' `launch_cc_session` (with `role="Errand"`, `parent_agent_id=<caller>`, hidden flag)
6. Argus injects hooks per Topic 2 (with `argus-workforce-*` prefix per Category F contributions)
7. First `UserPromptSubmit` hook fires → invokes plugin's `errand-instruction-injector` → plugin returns the three-layer composed prompt (see "Instruction injection" below) including the Launch Context block with `parent_agent_id` from step 2
8. Errand records: `{errand_id, parent_agent_id, dispatched_at, prompt, agent_id, tmux_window, status: "running"}`

**Instruction injection — three-layer composition:**

The first-fire UserPromptSubmit hook composes the errand's initial prompt as three layers:

```
[Layer 1: @-prefix file reference for static template]
@/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md

[Layer 2: launch-specific context block — generated per dispatch by Argus]
=== ARGUS LAUNCH CONTEXT ===
parent_agent_id: <X>
errand_id: <Y>
dispatched_at: <Z>
=== END LAUNCH CONTEXT ===

[Layer 3: user's original prompt]
<original prompt from dispatch_errand call>
```

The `@`-prefix on Layer 1 forces CC to ingest the FULL file into context, preventing spot-reading by lazy or context-conscious errand workers (**verification status:** UNVERIFIED — see Arranger Notes Open Q #10 for empirical-check sub-task + 3 alternatives if `@`-prefix proves unreliable). **Critical:** Layer 1's content must be fully ingested, not partially scanned.

**errand-instructions.md = single UNIVERSAL template** (Arranger authors at v1.5 implementation time):
- ONE template per workforce type (errand now; crew/crewmate in v2). NOT per-dispatch customized.
- Static file content; multiple errand sessions sharing a working directory all `@`-load the same template.
- Template references the Launch Context block (Layer 2) for per-dispatch data — does NOT hard-code parent_agent_id or any other launch-specific field.

**errand-instructions.md content sketch (universal template language):**
- "You are an **Errand** — a single-task agent dispatched by a parent session in the Argus orchestration system."
- "**Your launch context** (parent_agent_id, errand_id, dispatched_at) is provided in the `ARGUS LAUNCH CONTEXT` block of your initial instructions, immediately before the user's request. Read it. Communicate with your parent via Hermes `send_message` with `target=<parent_agent_id from launch context>`."
- "**Single-task workload:** complete the user's request. When done, send `complete: <result-summary>` to your parent via Hermes and idle. Argus' workforce plugin detects the completion message AND/OR the Stop-hook-with-zero-pending-tasks signal and auto-closes you (first-to-fire wins)."
- "**Do NOT** spawn sub-errands or sub-teams. Workforce nesting is not supported in v1.5."
- "**Do NOT** engage in extended back-and-forth with the user. If clarification is needed, send a Hermes message to your parent and wait. Your parent decides whether to re-dispatch with refined instructions."

**Why universal template (per Phase 6 CEO+Kyle review):** multiple errand sessions may share a working directory (because the per-parent hidden tmux session `<parent>-errands` co-locates them). The template-on-disk must be parent-agnostic — per-dispatch data is injected via the Launch Context layer at prompt composition time, not by templating the file itself. Same approach extends to v2 Crew/Crewmate (one crew-template, one crewmate-template, etc.).

**Dual close-on-idle signals (first-to-fire wins):**
- **Signal A (Stop hook + idle):** plugin subscribes to `session_stalled` events; errand-specific threshold default 30s after Stop with zero in-progress TodoWrite tasks → close errand via `close_session` (process-group kill per D11). Emits `errand_auto_closed`.
- **Signal B (completion message):** plugin subscribes to `message_sent` events from Topic 9 Hermes integration; filters for `sender=errand + recipient=errand.parent + content matches /^complete:/` → close errand. Emits `errand_completed`.

**Permission model (parent-only visibility per Phase 3):**
- `mcp://errands` returns only errands where caller is direct parent OR primary
- Peer-read explicitly NOT supported — errands are scratch workforce, not coordination targets
- Resource handler filters registry against caller's agent_id

**Per-parent tmux session lifetime:**
- `<parent>-errands` session stays claimed for parent's lifetime (NOT killed on last errand exit — kept ready for next dispatch)
- On parent's close, Argus cascading close handler kills the errands session

**Retention (per brainstorm D17 buckets):**
- Active errand records: live indefinitely while running
- Completed errand records: retained 4 hours (same bucket as command-result history)
- Failed errand records: retained 15 days (same bucket as autopsy logs — primary needs failure forensics)

**Naming convention (chosen by Kyle):**
- User-facing surface: **Crew / Crewmate / Errand** — used in tools, resources, CLI, conversation
- Formal type names in docs: **Choros / Choreutes / Eidolon** (Greek, etymological consistency with Hermes / Aletheia / Lethe / Argus)
- v1.5 ships only Errand (Eidolon). Crew/Crewmate (Choros/Choreutes — named multi-member teams) deferred to v2.

---

## v2 — Planned

### Hermes-as-plugin migration

- Hermes runs as Argus plugin sub-process (manifest sketched in v1 Topic 9 forward-looking design)
- Per-session Hermes sidecars deprecate — Argus' header-based identity replaces them
- `orchestrator-daemon` systemd service retires (Argus becomes Hermes' parent/supervisor)
- Sessions launched post-v2 use Argus-only `.mcp.json`; existing sessions continue with sidecars until relaunched (no forced migration)
- Migration phased per session relaunch cadence

**Architectural convergence note (2026-05-16):** Hermes wake-pump v5 (shipped tonight) uses experimental MCP capability declaration + notification push + Stop hook ack + per-session control socket — the same patterns Argus' plugin architecture (Topic 7 Category F hook injection + ZMQ control plane for plugin notifications) formalizes natively. Hermes-as-plugin migration should be conceptually smooth: Hermes' organically-evolved patterns map directly to Argus' formalized extension points.

### Crew / Crewmate (named multi-member teams)

- Generalization of the workforce subsystem from single-task Errands to **persistent** named multi-member teams
- Tool surface: `create_crew(name, kind?, initial_member_prompt?)` (parent inferred from caller per General Principle in v1.5), `spawn_crewmate(crew_name, prompt?)`, `clear_crewmate(id)`, `kill_crewmate(id)`, `kill_crew(name)`
- Resources: `mcp://crews`, `mcp://crews/{name}`, `mcp://crews/{name}/crewmates`
- **Persistence contract (key difference from Errand):** Crewmates do NOT auto-close on idle or completion. They persist for ongoing multi-task work. **Exit is ONLY** via explicit `kill_crewmate(id)` / `kill_crew(name)` tool call OR cascading on parent exit. `clear_crewmate(id)` (sends `/clear`) is the "reuse on new task" mechanism — clears context without exiting the session.
- Reuses Errand's machinery: claim model (per-parent hidden tmux session, but now `<parent>-crews` instead of `-errands`), instruction injection (three-layer composition with universal `crewmate-instructions.md` template), state tracking. Does NOT reuse close-on-idle (Errand-specific; Crewmates are persistent).
- Deferred to v2 because Errand-only ships fast and real Crew use cases will motivate the multi-member design.

### Input-injection: Hermes plugin is REQUIRED for this capability (resolved 2026-05-16)

**Decision:** Argus core does NOT ship input-injection. Plugins that need input-injection (e.g., a ralph-loop-replacement plugin) declare `dependencies.required = ["hermes"]` and invoke Hermes' channel-notification capability via the standard plugin-to-plugin Hermes tooling-plane MCP surface.

**The mechanism (Hermes wake-pump v5):**
- Hermes wake-pump v5 (`~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`) implements input-injection as a CC-proprietary `notifications/claude/channel` MCP extension
- 3-layer wake architecture: external channel notification + PreToolUse summary re-inject + Stop hook self-wake
- Battle-tested via 7-day proving period (success criteria: 99% WAKE_ACK rate, 0 ESCALATION, 0 FALLBACK_FIRE, multi-project coverage)

**Hermes as a tight Argus dependency (per Phase 6 Kyle review, Note #5):** Kyle's explicit framing — *"Require Hermes plugin for Hermes-needed functions. I'm ok with having Hermes as a tight dependency for Argus, limits Argus functionality if not installed."*

Practical consequences:
- Argus core ships without input-injection. Plugins that don't load Hermes can't call it.
- A subset of Argus' published plugin features (any that depend on Hermes — including the workforce/Errand plugin's close-on-idle Signal B per Topic 9) become unavailable if Hermes plugin isn't installed.
- Argus runs functionally without Hermes (lens + bash exec + lifecycle + claim model still work), but the orchestration ecosystem treats Hermes as a standard part of the install.
- No separate "Argus-native input-injection" primitive is ever built. The dual-plane plugin architecture is sufficient — Hermes plugin's capability flows to dependent plugins via standard dependency-graph mechanics (Topic 6).

This makes the design cleaner: input-injection lives in Hermes, where the wake-pump v5 work has already proven the right architecture. Argus doesn't recreate it; Argus orchestrates plugins that use it.

---

## v3 (gated)

### Registry absorption (brainstorm D13)

**Only consider after Hermes simplification efforts land OR explicitly stall.** Until then, Argus is a lens + workforce platform, NOT a registry. If unblocked:

- Aletheia key references (by path, never storing key material)
- Parent/role registry duties absorbed from Hermes
- Possibly durable-execution-style task resumption (Temporal-pattern, not the dependency)

---

## Deployment & Migration

### v1 build sequencing (Arranger guidance — foundation-first)

| Phase | Topics | What ships | Depends on |
|---|---|---|---|
| A | 1, 6 | Daemon foundation + plugin architecture core | — |
| B | 2 | Hook injection + state observation + claimed-session model | A |
| C | 3 | Bash exec wrapper | A |
| D | 4 | Lifecycle primitives | B + foundation |
| E | 5 | Cross-session permissions | registry + state |
| F | 7 | Plugin extension points | A (plugin core) |
| G | 9 | Hermes integration v1 (consumer) | events + extension points |
| H | 8 | Workforce/Errand plugin (= v1.5) | F + G |

### Dual-hook coexistence period (v1 ship → v2 Hermes-as-plugin migration)

During the window between Argus v1 ship and Hermes-as-plugin v2 migration, existing Hermes hooks (e.g., `orchestrator.hooks.hermes_hook` installed on `PreToolUse`/`PostToolUse`, which are NOT `argus-` prefixed) will coexist with Argus' new `argus-*` hooks. Both fire on every tool call.

- **Cost:** ~2× hook invocations per tool call. Negligible at typical traffic.
- **Ownership boundary:** Hermes hooks continue publishing to orchestrator-daemon for Hermes messaging state. Argus' `argus-*` hooks publish to Argus' HTTP endpoint for session-state observation. They observe different state — no overlap, no disagreement to reconcile.
- **Topic 2 invariant preserved:** Argus only reads/writes hook entries with `argus-` prefix; Hermes hooks (any other name) are untouched (per Topic 2 settlement).
- **Consolidation at v2 migration:** when Hermes migrates to Argus plugin form (v2), Hermes' hook contributions consolidate under the `argus-hermes-*` prefix (per Topic 7 Category F hook contributions). Dual-hook period ends; single hook namespace under Argus' management.
- **No operator action required during v1.** This is documented for observability — operators should understand both hook layers fire and why.

### Migration from current launch-*.sh scripts

Argus' launch tools **wrap** existing scripts (per brainstorm D3) — no rewrite needed:
- Existing scripts continue to work standalone (e.g., `./launch-ceo.sh --fresh` still works without Argus running — fallback/disaster recovery)
- Post-v1 ship: NEW sessions use Argus' launch tools; EXISTING sessions migrate at next relaunch (no forced migration)
- Brick-wall settings + per-session Hermes sidecar both stay during v1; Argus wraps without rewriting them
- v2 Hermes migration removes sidecars naturally as part of that migration

### Sentinel coexistence + handoff

Sentinel has multiple roles, each with an independent retirement gate. The Argus design covers one; the others coordinate with other systems' rollouts.

| Sentinel role | Retirement gate | Source |
|---|---|---|
| Stalled-pattern-detector (regex on pane content; 60s loop) | Argus v1 ships + ≥1 week stable stalled-detection on real sessions | This document |
| `#SEND-KEYS` force-send (delivery watcher) | Per Hermes wake-pump v5 §11: 7-day battle-test (99% WAKE_ACK rate, 0 ESCALATION, 0 FALLBACK_FIRE, multi-project coverage) | `~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md` |
| Permission-prompt force-submit-after-30s | **PERMANENT** | This document + Hermes v5 |
| Crashed-shell-on-foundation-paths recovery | **PERMANENT** | This document + Hermes v5 |
| Memory-injection layer (`feedback_no_idle_drop_after_tool_error.md`) | **PERMANENT** — agent self-awareness; defense in depth alongside Argus monitoring | This document |

- **v1 ship:** Sentinel keeps doing ALL current roles. Argus does NOT take over any of them.
- **Post-v1 stable:** stalled-pattern-detector role retires (Argus' hook-correlation stalled detection covers this with higher accuracy).
- **Post-Hermes-v5 stable:** `#SEND-KEYS` force-send role retires per Hermes' gate.
- **Argus' send-keys uses the existing `#SEND-KEYS` tag invariant** so Sentinel can identify Argus' send-keys and not interfere during the coexistence window.

### Resource subscription (resolves Open Item 4)

- v1 implements basic MCP `resources/subscribe` — supports actively-processing sessions wanting change notifications
- Idle-waking via subscription is **explicitly NOT a goal** — that's Hermes' wake-pump domain
- Documented limitation: "subscriptions deliver notifications to processing sessions; for idle-session wake, use Hermes messages"

### v1 → v1.5 → v2 → v3 sequencing summary

- **v1:** Argus core ships first. Substantial scope (plugin platform is real engineering work). Most likely several weeks of focused PM+TL effort.
- **v1.5:** Workforce plugin fast-follow. Leverages everything from v1. Direct response to Anthropic Agent-billing change.
- **v2:** Hermes-as-plugin migration + Crew/Crewmate. Major operational shift (deprecating orchestrator-daemon + sidecars). Separate design cycle.
- **v3 (gated):** Only if Hermes simplification efforts land separately.

---

## Anti-Goals (preserved from brainstorm)

To prevent scope creep:

- **Not a Hermes replacement** in v1. Argus is consumer + state aggregator. v2 absorbs Hermes via plugin migration but Hermes stays a logical system; just runs under Argus.
- **Not a Sentinel replacement.** Sentinel keeps permission-prompts and crashed-shell-on-foundation-paths. Argus' state advantage is for orchestrator-managed sessions only.
- **Not an Aletheia replacement.** Aletheia owns memory/journal/status. Argus' per-session ephemeral state is operational data, not memory.
- **No idle-watchdog.** Idle is expected. System does NOT alert on idle sessions (brainstorm D20).
- **No generic terminal abstraction.** Tmux-only (D2).
- **No CI/PR automation.** Not a Codex/Composio-style coding-agent orchestrator.
- **No multi-host / cluster mode.** Single-machine, single-tmux-server deployment.
- **No mcp://self self-awareness resource** (rejected in Phase 3 — idle/stalled sessions can't poll; working sessions have no reason to).
- **No multi-PM `wait_for` / workspace claim primitives in v1** (rejected in Phase 3 — Hermes handles cross-session signaling; TL-on-TL `wait_for` flagged for v2 if pain emerges).
- **No fleet-wide attention interrupt** (already in Hermes broadcast).
- **No Argus self-observability dashboard** (tool unavailability IS the signal in v1; v2+ if needed).
- **No `inject_input` capability in v1** (rejected per Topic 7 — Hermes has graceful approach; v2 investigation may produce Argus-native equivalent).

---

## Arranger Notes

### New protocols / unimplemented patterns

- **Dual-plane sub-process plugin architecture** (Control Plane = ZeroMQ over UDS + Tooling Plane = standard MCP per plugin) — Argus is the first system in Kyle's ecosystem to use this pattern. Reference research in journal Topic 1.
- **HTTP MCP transport with header-based session identity** — replaces the current per-session Hermes sidecar pattern. Each `.mcp.json` is Argus-aware via `X-Argus-Agent-Id` + `X-Argus-Token` headers, injected by Argus' launch tool. Confirmed by Gemini research that Claude Code supports `"type": "http"` and `"type": "sse"` natively in `.mcp.json` since mid-2025.
- **`argus-` prefix hook ownership pattern** in `.claude/settings.json` — Argus owns only entries with this prefix; user-defined hooks (any other name) are untouched. Resolves brick-wall-settings interop concern from brainstorm Open Item 2.
- **Sentinel-bracketed output capture via `tmux pipe-pane`** — pattern from bnomei/tmux-mcp for clean structured output from a stateful exec pane.
- **Claimed-session model (supersedes brainstorm D8 isolated socket)** — Argus tracks only tmux sessions explicitly claimed; unclaimed sessions are invisible. SQLite-persisted claim list. Kyle's personal tmux work stays unaffected.
- **Stalled-state detection via hook correlation** — Stop hook + in-progress TodoWrite tasks + not blocked-on-user + threshold = `stalled`. First-class state; emits forensic autopsy snapshot; NO auto-recovery (supervisor decides). Resolves the 2026-05-13 PM-Hermes incident class.
- **Per-plugin SQLite WAL with namespaced state directories** — plugin schema isolation. Hot-reload tolerates concurrent reads/writes via `PRAGMA busy_timeout=5000`.
- **Threaded process supervisor (dedicated OS thread, not asyncio loop)** — survives event-loop stalls; owns `waitpid`, heartbeats, SIGKILL authority.
- **Linux `pdeathsig` (PR_SET_PDEATHSIG)** on plugin spawn — orphan prevention if Argus is OOM-killed.
- **`@<absolute_path>` prefix instruction injection** for Errand plugin first-fire hook — forces full-file context ingestion, preventing spot-reading.

### Open questions (Arranger investigation needed)

1. **Exact Anthropic Python MCP SDK version + transport library** for Argus' HTTP MCP server. Multiple options exist; Arranger picks specific library based on current SDK state.
2. **PyZMQ + Rust ZeroMQ ABI compatibility** at specific versions — needed for Hermes-as-plugin migration in v2 (Hermes is Rust).
3. **Python threading + asyncio interop model** — Python 3.11+ recommended for `asyncio.to_thread` + cleaner cross-thread coordination, but Arranger verifies.
4. **TCP localhost vs UDS-HTTP transport for Argus' MCP server** — TCP localhost is simpler with universal client support; UDS-HTTP is more locked-down (file permissions) but Anthropic MCP SDK support varies. v1 starts with TCP localhost + token auth; v2 hardening could move to UDS-HTTP.
5. **CC's behavior on `argus_managed` nested-key hooks vs prefix-named flat hooks** in `.claude/settings.json` — design chose prefix-named (Topic 2) which has fewer schema-compatibility concerns; Arranger verifies that prefix-named flat hooks work as expected across CC versions.
6. ~~**Hermes' graceful input-injection mechanism**~~ — **RESOLVED 2026-05-16.** Hermes wake-pump v5 (`~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`) ships the CC-proprietary `notifications/claude/channel` MCP extension (3-layer: external channel notification + PreToolUse summary re-inject + Stop hook self-wake). Argus v2 inherits this via Hermes-as-plugin migration; plugins gain `inject_input`-equivalent natively via Hermes dependency. No separate Arranger investigation needed.
7. **Specific TOML library + schema validation library** for plugin manifest parsing — TOML 1.0 is standard; Pydantic for validation is conventional in Python ecosystem.
8. **errand-instructions.md content** — actual content to be authored at v1.5 implementation time based on Phase 8 sketch (single-task workload, Hermes communication, no sub-errands, no extended back-and-forth).
9. **Per-plugin MCP server spawn mechanism** — plugin runs its own MCP server (stdio per manifest's `tooling_mcp_command`); how Argus pipes/aggregates this with its own MCP-over-HTTP needs specific protocol choices.

10. **`@<absolute_path>` instruction injection behavior — UNVERIFIED.** Errand plugin's first-fire hook (Topic 8) claims that prepending `@/path/to/file` forces CC to ingest the full file into context, preventing spot-reading. **This assumption is empirically unverified.** Phase 8 worker should verify BEFORE relying on it as the load-bearing mechanism for errand instructions. If `@`-prefix does NOT reliably force full-read, alternatives: (a) prepend file contents directly into the prompt string; (b) errand-instructions.md begins with explicit "first action: Read this entire file" instruction; (c) inject via channel notification with `content` set to instructions (using Hermes wake-pump v5 / Argus-inherited plugin capability per Open Q6 resolution).

### Arranger input memories (read before planning)

Per CEO review item H — 8 memories captured during the 2026-05-16 wake-pump arc provide directly relevant context for Argus development:

- `feedback_wake_pump_design_intent.md` — Kyle's wake-pump design intent (3+ projects depend on it; system primitive)
- `feedback_silent_hook_drain_pattern.md` — silent-drop failure mode the v5 design solves
- `feedback_user_prompt_submit_hook_no_fire_send_keys.md` — empirical CC hook firing behavior (relevant for Argus' `argus-user-prompt-submit` hook)
- `feedback_sentinel_is_ceo_delivery_watcher.md` — Sentinel's current role (Argus coordinates with this)
- `feedback_pytest_structural_enforcement.md` — Strategy 1 lesson (Argus' worker briefs should cite this)
- `feedback_ceo_resume_not_fresh_doctrine.md` — CEO continuity discipline (Argus launch tools should preserve)
- `project_anthropic_subagent_policy_argus_dependency.md` — THE forcing function for Argus v1.5 timing
- `project_agent_tool_cgroup_share.md` — OOM root cause that Argus' workforce subsystem inherits awareness of (see Goal #4 caveat)

### Usability lens — Aletheia parallel observations

Parallel review: `~/Projects/kyle-projects/aletheia/docs/working/2026-05-16-ceo-aletheia-usability-observations.md` identifies 12 friction items in Aletheia's current ergonomics. Argus' design pattern of *rich queryable state via MCP resources* is the OPPOSITE of Aletheia's current friction around `claim` + `entry_id` + handoff peek-vs-consume.

**Arranger should apply the Aletheia usability lens during Phase 2 implementation** to avoid replicating Aletheia's ergonomic traps in Argus' tool/resource surface. Especially: error messages should be specific (not generic); resource queries should compose (avoid forcing N round-trips for related data); tool arguments should accept what users naturally have (avoid forcing lookups for IDs the user doesn't track).

### Key design decisions (pointers — full trail in journal)

- **D-Topic-1:** Python daemon + Dual-Plane Sub-process Architecture + MCP-over-HTTP transport. Foundational choice — everything else inherits.
- **D-Topic-2:** Prefix-named `argus-*` hooks + HTTP hook POST endpoint with token auth + pattern-matched pane classification. Resolves brainstorm Open Item 2.
- **D-Topic-3:** 7 design-level bash exec patterns. Stateful exec pane.
- **D-Topic-4:** 10s heartbeat / 30s TTL with liveness double-check on takeover; sha256-hashed break-glass token; per-role stalled thresholds (PM/TL/Specialist/Worker = 60s; CEO = off); full autopsy contents; yield primary-auth + reclaim break-glass-auth. Resolves brainstorm Open Item 7.
- **D-Topic-5:** Router-level enforcement; ancestor + peer + primary rules; signed control-plane caller context for plugins; resource scoping by visibility.
- **D-Topic-6:** TOML manifest; install/enable CLI; lifecycle state machine with exponential backoff; hard+soft dependency graph with cycle detection; upgrade with rollback.
- **D-Topic-7:** 6 plugin categories (A-F) with extension protocols. `inject_input` REJECTED in v1 form (Hermes-routed instead; investigation note for v2).
- **D-Topic-8:** Workforce/Errand plugin design — first plugin exercising v1 platform. Dual close-on-idle (Stop-hook AND Hermes completion-message). `@`-prefix instruction injection.
- **D-Topic-9:** Argus consumes Hermes admin socket events in v1; exposes inbox as resource per D19; forward-looking spec for v2 Hermes-as-plugin migration.
- **D-Topic-10:** Resolves brainstorm Open Items 4 (basic subscription support), 5 (Sentinel coexistence), 6 (Sentinel handoff post-stability-proof). v1 build sequencing (foundation-first phases A-H).

---

## Source Artifacts

1. **Predecessor brainstorm:** `~/Projects/ideas/kyle/argus-tmux-cc-orchestrator.md` — 24 decisions, 7 open items; all 7 open items resolved in this design
2. **Decision journal:** `~/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/dramaturg-journal.md` — full Dramaturg trail (Vision Baseline × 3, Vision Expansion × 2, Topic Map, 10 Phase-5 decisions with verbatim user input)
3. **Research artifacts (Gemini):**
   - 2026-05-13 brainstorm session (24-decision foundation)
   - 2026-05-13 deep-research session (12m9s landscape scan; existing tmux MCP servers + plugin patterns)
   - 2026-05-15 brainstorm round 2 (plugin loading model pressure-test; consensus score 10)
   - 2026-05-16 web search (Claude Code HTTP/SSE MCP transport support verification)
4. **Existing-art references:** `bnomei/tmux-mcp` (Rust; async command tracking + buffer explorer + MCP resources + isolated sockets), `nickgnd/tmux-mcp` (Python; pane content as resources + shell-aware exit status), `rinadelph/tmux-mcp` (launch_agent + message timers + auto-cycle), `maecapozzi/Claude Orchestrator` (process-group kill via setsid + `kill(-pid)`), `ComposioHQ/agent-orchestrator` (plugin slots + worktrees + escalation), `erkandogan/oh-my-team` (hub+bridge architecture + 12 mythological agents + hooks.json)
5. **Existing launch scripts (wrap targets):** `~/Projects/launch-ceo.sh`, `~/Projects/launch-security-guard.sh`, `~/Projects/launch-pm-hermes.sh` (etc.)
6. **HTML render kit (for Phase 6 review):** `~/Projects/kyle-projects/skills-work/elevated-stage/dramaturg/docs/working/html-upgrade/`

---

## Tags

`#argus #mcp #tmux #orchestration #design #plugin-architecture #workforce #errand #dramaturg-complete #2026-05-16`
