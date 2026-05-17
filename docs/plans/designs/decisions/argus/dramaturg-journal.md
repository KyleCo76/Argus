# Argus — Dramaturg Decision Journal

**Topic:** Argus (tmux + Claude Code MCP orchestrator)
**Started:** 2026-05-14
**Brainstorm source:** `~/Projects/ideas/kyle/argus-tmux-cc-orchestrator.md` (24 decisions, 7 open items)
**Session shape:** Streamlined — brainstorm covers most of Phases 2–4 work; Phase 5 focuses on open items + implementation-readiness gaps.

---

## ⚠️ Top-of-Doc Notes (Read FIRST — Arranger directives)

These notes are surfaced at the top per Kyle's request (2026-05-16, during Topic 9 settlement) so they're top-of-mind when Arranger reads this document.

### Note 1: Shell support is shell-agnostic, NOT bash-only
Kyle uses **zsh**, not bash. The design uses the word "bash" in several places (especially Topic 3 — Bash exec wrapper) but the actual support requirement is **common POSIX shells (bash, zsh)**, not bash specifically. The design patterns chosen in Topic 3 (sentinel-bracketed output capture via `tmux pipe-pane`, explicit `$PWD` / `env` echo for state tracking, `echo $?` for exit code) all work in bash AND zsh because they use POSIX-compatible constructs. Fish shell support deferred to v2 if needed (different syntax for some idioms).

**Arranger should:** treat "bash" terminology in the design as shorthand for "user's shell (POSIX-compatible: bash or zsh)"; verify the exec pane implementation works in zsh as the primary target; document fish as a deferred concern.

### Note 2: Phase 6 review uses Dramaturg HTML Kit
Phase 6 (Review Loop) of this Dramaturg session will use the HTML render kit at:
`~/Projects/kyle-projects/skills-work/elevated-stage/dramaturg/docs/working/html-upgrade/`

The kit produces a tabbed interactive HTML doc (Overview / Phased Roadmap / V1 / V2 / V3+ / Arranger Notes / Journal) with a persistent notes sidebar, per-tab review status controls, and an Opus-rendered fidelity report. This supersedes the default "one section at a time in chat" Review Loop pattern from the Dramaturg skill.

**Arranger should:** be aware that the design doc was reviewed via HTML kit — the markdown design doc in this directory is the canonical source, but Kyle's review feedback may reference HTML tab navigation (e.g., "the V1 tab's deployment section") which maps to design doc sections. The journal captures the section-approval decisions Kyle made during HTML review.

---

## Vision Baseline
**Phase:** Phase 2 — Vision Loop
**Date:** 2026-05-14

**What:** Argus is a systemd-managed daemon + MCP server with four surfaces:
1. **Session launch wrappers** — typed tools wrapping the existing `launch-*.sh` scripts (`launch_session` for general bash, `launch_cc_session` for CC sessions with role enum, `launch_system_session` for system-level sessions like SysAdmin / Security Guard).
2. **Bash command execution wrapper** — fires shell commands in a dedicated "exec pane" paired with each orchestrator-managed session, returning structured output (`{stdout, stderr, exit_code, duration, command_id}`). Sync for short commands; async via `command_id` polling for long-running. Coexists with CC's built-in Bash tool — Argus is the surface when you want structured output, durability, searchability, async polling, audit trail, or to run in a different pane/directory.
3. **Hybrid state observation** — hooks-based semantic state (PreToolUse / PostToolUse / Stop / UserPromptSubmit / Notification / TodoWrite mirror) injected into orchestrator-managed CC sessions, complemented by `pane_tty` + `ps -t` liveness checks. Surfaces state as MCP Resources.
4. **Lifecycle management** — close/interrupt with process-group kill (setsid + `kill(-pid)`), primary-lock with TTL'd heartbeat + break-glass admin CLI, stalled-state detection (Stop-hook + in-progress-tasks correlation), Hermes inbox wrapping (Hermes notifies Argus on send/read), buffer explorer (probe-and-refine `search_buffer` / `subsearch_buffer` on pane scrollback).

v1 is a thin lens over tmux — NOT a Hermes replacement (Hermes still routes messages), NOT a Sentinel replacement (Sentinel keeps permission-prompt + foundation-path crashed-shell recovery), NOT an Aletheia replacement, NOT a registry (registry absorption deferred to v3 gated on Hermes simplification efforts).

**Why:** Today CEO, PMs, and TLs behave like sysadmins — parsing ANSI-polluted scrollback, remembering session lists by hand, babysitting launch scripts (focus steal, stuck-at-submit), and consuming CC's Bash tool output as raw text. The 2026-05-13 PM-Hermes incident exposed the post-tool-error idle drop pattern as a failure mode invisible to every existing monitoring layer (Hermes heartbeat green, `ps` shows CC running, `pane_pid` is the bash wrapper). The load-bearing value is **structured determinism**: orchestrator sessions consume typed JSON state and structured command results rather than parsing terminal output by eye. Token savings are a side benefit. Primary-lock with break-glass solves the CEO-crash-orphans-orchestration problem that has no clean answer today.

**How used (concrete scenarios):**
1. CEO launches a PM via `launch_cc_session(role="PM", parent_agent_id="ceo-1", workdir="...", launch_command="./launch-pm-hermes.sh ...")` — Argus wraps the existing script's mechanics (token issuance, sidecar prep, brick-wall settings), exposes the result as a typed JSON response, and registers the session in Argus' state.
2. PM runs a build: `run_command(directory, "npm run build")` — returns `{stdout, stderr, exit_code, duration}` cleanly from a dedicated exec pane; CC's pane scrollback stays clean. For long commands: `start_command` returns `command_id`, polled later via `mcp://commands/{command_id}/result`.
3. CEO queries `mcp://sessions/pm-foo` to learn `{state: "processing", current_tool: "send_message", last_seen_at: ..., last_tool_result: ...}` — replaces tmux `capture-pane` + regex.
4. PM hits post-tool-error idle drop; Argus detects `stalled` via Stop-hook fired + ≥1 in-progress task + no further hook event within 60s; emits `on_session_stalled` → Hermes-notify CEO. Argus does NOT auto-recover (D24); CEO decides intervention.
5. CEO crashes hard; primary-lock TTL expired or stuck; Kyle runs `argus-ctl release-primary --token <X>` from a shell outside CC to release the lock and relaunch.
6. CEO inspects scrollback 200 lines back without ingesting whole pane via `search_buffer(agent_id="pm-hockey", query="ERROR")` — returns matching lines + context only.
7. CEO queries `mcp://sessions/pm-foo/inbox` for read-status of sent Hermes messages — sees `{unread: 1, last_sent_at: ..., last_read_at: ...}`. Hermes feeds send/read events into Argus over admin socket; Argus is the lens, Hermes is the source of truth.

**Boundary clarifications (added this session):**
- The bash-command wrapper *complements* CC's Bash tool. Each tool has a clear best-use: CC's Bash for quick local exec in the current session; Argus' wrapper for structured/durable/searchable/async output or cross-pane execution.
- The exec-pane model is **dedicated per session** — each orchestrator-managed session has a paired exec pane in the same tmux window. Commands don't pollute the CC pane's scrollback; shared env (cwd, exported vars) across commands; pane persists for session lifetime.

**User confirmed:** yes
**Research during vision:** None — all feasibility claims (hook injection into `.claude/settings.json`, `pane_tty` + `ps -t`, SQLite WAL, process-group kill via setsid + `kill(-pid)`, MCP Resources for tmux entities, async command-tracking with stable command IDs, MCP resource subscriptions not waking idle CC sessions) were validated during the 2026-05-13 brainstorm via Gemini deep-research and direct README inspection of bnomei/tmux-mcp, nickgnd/tmux-mcp, rinadelph/tmux-mcp, maecapozzi/Claude Orchestrator, ComposioHQ/agent-orchestrator, oh-my-team. Phase 5 will research implementation-level choices (daemon language, command-pane semantics, etc.) but no vision-level feasibility risks remain.
**Status:** settled

---

## Vision Expansion
**Phase:** Phase 3 — Vision Expansion
**Date:** 2026-05-14
**Sources:** Dramaturg ideation (Source 1), Gemini creative ideation (`mcp__gemini__gemini-brainstorm`, 1 round; consensus score 9) (Source 2)

**Accepted (vision-level additions to the 24-decision brainstorm):**

- **Stateful exec pane contract** — the dedicated per-session exec pane is explicitly stateful: PWD/env/exported vars persist across commands in the same pane. A `reset_exec_pane(agent_id)` tool gives the supervisor a clean-slate option. Argus tracks PWD/env delta as part of session state so it's queryable. (Pairs with the bash-wrapper addition from Phase 2.)

- **Interactive command detection** — when a `run_command` produces no output for N seconds AND no exit code AND a known-prompt pattern matches (e.g., `Password:`, `[y/N]`, `(continue)`, `Enter passphrase`), Argus emits `interactive_blocked` event with `probable_cause`. Same philosophy as D23/D24 stalled detection: detect and notify, supervisor decides recovery (send input, send Ctrl+C, kill).

- **Daemon restart reconciliation** — on `orchestrator-daemon` restart, Argus loads SQLite registry, walks known sessions, re-runs `ps -t` + `pane_tty` checks for liveness, sets semantic states to `unknown` until next hook arrives, emits `daemon_restarted` event so primary knows there's a brief state-blind window. This refines D12 (SQLite WAL is the persistence mechanism that makes this possible).

- **Layered state source-of-truth hierarchy** — `ps -t` is authoritative for liveness (alive/dead/zombie); hooks are authoritative for semantic state (idle/processing/current_tool/stalled). If they disagree for >5 seconds (configurable per D17), Argus emits a `state_diverged` event. Generalizes D9's hybrid-detection rationale and makes the divergence explicit rather than implicit.

- **Stalled-state autopsy snapshot** — when `on_session_stalled` fires (per D23), Argus auto-captures forensic context: last ~200 lines of pane content + last_tool_result + current_tool + pending TodoWrite mirror + last ~10 hook events. Snapshot written to `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json` and exposed as a resource for the supervisor. Extends D18 (per-session ephemeral state dir) and D24 (Argus doesn't auto-recover; supervisor decides) by giving the supervisor the data needed for an informed decision.

- **Yield + reclaim primitive ("Take the Wheel" / interactive passthrough)** — primary-only tools `yield_session(agent_id, reason)` and `argus-ctl reclaim-session <agent_id>`. While yielded: Argus pauses the session's hook processing, marks state `yielded_to_operator`, and surfaces a visible note in primary's state. Operator (Kyle) attaches via `tmux attach -t claude`, deals with the interactive situation (merge conflict, OAuth flow, git credential prompt), and reclaims to resume hook-driven state tracking. Bridges the structured-determinism world to inherently-interactive cases.

- **Background process tracking** — when `run_command` returns with `exit_code: 0` but background processes exist in the exec pane (detected via `pgrep --parent` or `jobs -l`), Argus captures `background_pids: [...]` on the command result. Exposed as `mcp://sessions/{id}/background_procs` resource. The existing D11 process-group kill on `close_session` wipes them at session end; this addition makes them visible during the session's lifetime.

- **`tail_command` resource for long commands** — long commands stream output to per-session state dir as they run. `mcp://commands/{command_id}/tail?last_n=50` returns the last N lines of in-flight output. Complementary to D14's poll-for-final-result; gives supervisor progress visibility for 10-minute compiles, multi-minute `pytest` runs, etc.

- **Cross-session permission model: parent→child (transitive) + peer-read** — CEO has read+act access to every descendant in the tree (PMs and their TLs and their workers, transitively). PM has read+act access to its own TLs/workers. Peers at the same level (e.g., two PMs under CEO) can READ each other's state resources (helpful for "is PM-foo done yet?") but cannot ACT on a peer (no `yield`, `close`, `run_command` cross-peer). Primary (CEO) is super-admin.

- **Universal pane/window tracking with classification** — Argus tracks EVERY pane/window in its isolated tmux socket, not just orchestrator-launched ones:
  - **Argus-managed CC sessions:** full semantic state per D9 + new states above
  - **Non-Argus bash panes:** classified as `present:user-interactive` (Kyle commonly opens these for ad-hoc CLI work — expected behavior, no flag)
  - **Non-Argus CC sessions:** classified as `present:rogue`, **direct notify to CEO** (Hermes-notify primary). CEO decides whether to close-relaunch or leave standing. Could be a legitimate ad-hoc CC, but could also be an unauthorized PM/TL launch — security-relevant. Generalizes the brainstorm's D9 "stretch goal" of detecting non-Argus-launched windows.
  - Implicitly merges Pass 3 candidates "unmanaged tmux activity audit" and "orphan session adoption on startup" — both fall under "Argus tracks everything in its socket and classifies each."

- **Hooks drift detection** — Argus periodically (or on next hook arrival from a session) verifies the injected hooks are still in the session's `.claude/settings.json`. If a session's settings file was rewritten externally and Argus' hooks are gone, emit `hooks_missing` event so supervisor knows that session's state is now unobservable. Pairs with the brick-wall-settings invariant. **Scope:** v1 or v2 decision deferred to Phase 4 / 5 scoping.

**Rejected:**

- **`mcp://self` self-awareness resource** — sound reasoning from Kyle: idle/stalled sessions can't poll (they're not processing), and a working session has no natural reason to query its own state record. Stalled detection routes to CEO who verifies and acts; self-reflection would only catch the cases where the session is healthy enough to query but not so unhealthy that it needs to. Net: low utility for the cost.

- **Multi-PM coordination primitives in v1 (`wait_for`, `claim_workspace`)** — PMs are strictly project-scoped, so cross-PM information needs are rare. The legitimate case (PM-Aletheia waiting on PM-Hermes) is a **CEO gate** — CEO reviews + approves + notifies the waiting PM. Argus stays out of cross-PM coordination; Hermes handles signaling.

- **Fleet-wide attention interrupt** — already being integrated into Hermes (broadcast message feature). Out of scope for Argus.

- **Argus self-observability tool (`argus-ctl daemon-status` health view)** — not needed in v1. Argus tool unavailability IS the status indicator (tools fail). Later-version feature if real operator need emerges.

**Tabled:**

- **TL-on-TL `wait_for` primitive** — Kyle flagged: if cross-TL waiting becomes painful within a PM's TL fleet, revisit in v2. Defer; don't pre-build.
- **Hooks drift detection ship version (v1 vs v2)** — accepted as a capability; the v1/v2 timing is a Phase 4 / Phase 5 scoping decision.

**Vision Baseline updated:** yes — see updated Vision Baseline below.

**Status:** settled

---

## Vision Expansion (Round 2 — Phase 3 continuation)
**Phase:** Phase 3 — Vision Expansion (continued)
**Date:** 2026-05-14 → 2026-05-15

After Round 1's enrichments and the universal-pane-tracking refinement, Kyle introduced two major scope additions driven by the 2026-05-15 Anthropic announcement that Claude Code's Agent tool will move to API per-token billing (devastating cost change for the existing CC subagent workflow). These additions expand v1 substantially beyond the brainstorm's "1-3 days" estimate.

**Accepted (Round 2):**

- **Claimed-session model (refines / supersedes D8)** — Argus tracks tmux sessions explicitly claimed at first launch (root claim from CEO launch) or auto-claimed by Argus-spawned tmux sessions. Unclaimed sessions are completely invisible — Argus doesn't enumerate them or act on them. SQLite-persisted claim list survives daemon restart; claimed sessions that vanished get marked accordingly and are NOT auto-reclaimed if the name reappears (treated as new unclaimed). Optional `ignored_session_patterns` config provides belt-and-suspenders defense-in-depth. **Supersedes D8** (isolated tmux socket): same isolation outcome, simpler setup, matches how the existing scripts already use the default socket. The "managed CC spawns rogue tmux session" gap is acknowledged and accepted (no auto-claim path available to managed sessions; future v2 mitigation could enumerate-and-warn without claiming). Refines the Pass-3 universal-pane-tracking acceptance: classification (`present:user-interactive`, `present:rogue`, etc.) now applies *within the claimed-session boundary*, sharpening the security signal.

- **First-class plugin architecture in v1** — Argus core ships with a formal plugin API: plugin registration, lifecycle hooks for plugins (load/init/shutdown/error), SQLite schema isolation (per-plugin namespaced tables), and MCP tool/resource extension points (plugins can register new tools, new resources, and new hook event handlers). Kyle has multiple plugin candidates in mind beyond the workforce subsystem, so N=1 over-engineering risk is moot. v1's internal structure must accommodate this from day 1; not a v2 retrofit. **This significantly expands v1 scope beyond the brainstorm's "stateless translation layer" framing** — v1 is now both a lens AND an extensible platform.

- **Workforce subsystem as v1.5 (first plugin)** — driven by the urgent need to replace CC's Agent tool (which is becoming API-billed). Ships immediately after v1 as the first formal Argus plugin, exercising the plugin API designed in v1.

  **v1.5 Workforce surface (Errand only — Crew/Crewmate deferred to v2):**
  - `dispatch_errand(prompt, parent_agent_id, ...)` — fire-and-forget single-task agent. Spawns a full CC session (NOT `-p` mode — that's the whole point of avoiding API billing) in a per-parent hidden claimed tmux session (e.g., `ceo-errands`, `pm-aletheia-errands`). The hidden session is auto-claimed by Argus on first errand-dispatch from that parent.
  - `kill_errand(id)` — emergency close (defaults to graceful, per D11)
  - `compact_errand(id)` — sends `/compact` to the errand's pane (per side-note generalization; `compact_session` works on any session including errands)
  - `mcp://errands` — list of all active errands (scoped per-permission-model: parent sees its own errands; CEO sees all errands recursively)
  - `mcp://errands/{id}` — errand state record + dispatched-prompt-preview
  - **Close-on-idle (errands only):** Stop hook + zero in-progress TodoWrite tasks + idle-after-completion threshold (e.g., 30s configurable per D17) → Argus auto-closes the errand. Belt-and-suspenders: errand-instructions also tells the errand to send a "complete" message to its parent as its last act, which Argus catches via Hermes integration (per D19) and uses as a faster signal. First-to-fire wins.
  - **First-fire instruction injection:** Argus injects a `UserPromptSubmit`-on-first-event hook that side-loads `errand-instructions.md` (canonical location: `~/Projects/argus/instructions/errand-instructions.md` or per plugin convention) as a user-message prefix on the very first interaction. Cleanly avoids the parent-cwd CLAUDE.md collision Kyle flagged.
  - **Visibility:** Errands are scoped to their parent — invisible to peers (peer-read does NOT extend to errands; errands are scratch workforce, not coordination targets). CEO sees down the whole tree per the transitive parent rule.
  - **Crew/Crewmate (deferred to v2):** named multi-member persistent teams. Will reuse most of the Errand machinery (claim model, instruction injection, state tracking) when it lands. Decision to defer is based on "ship Errand fast to relieve billing pain; let real Crew use cases motivate the v2 design."

- **Naming convention: Crew / Crewmate / Errand (user-facing); Greek (formal types)** — all user-facing surfaces (tools, resources, CLI, conversation, docs intended for daily use) use the English vocabulary. Greek (Choros / Choreutes / Eidolon) appears only in formal type-system documentation as etymological notes. So `dispatch_errand(...)` is the tool, "errand" is the daily noun, and "Eidolon" is the formal type name internal to the system. This avoids both vocabulary tax and CC-vocabulary collisions.

- **`compact_session(agent_id)` tool (Kyle's side-note)** — sends `/compact` via send-keys to a target pane. Works for any session in the cross-session permission model (primary, child sessions, errands). Generalizes — also gives `compact_errand`, `compact_pm`, etc., as semantic aliases on top of the same primitive.

**Rejected (Round 2):** None — Kyle has accepted all proposals.

**Tabled (Round 2):**
- **Crew / Crewmate (named multi-member teams)** — explicit v2 deferral. Will reuse Errand infrastructure when it lands.
- **Plugin-architecture mechanism details** (registration API, schema isolation strategy, MCP extension model) — captured at vision level; specific design is Phase 5 territory.
- **Errand close-on-idle threshold tuning** — vision is "configurable per D17"; specific defaults and tuning are Phase 5.

**Vision Baseline updated:** yes — see updated Vision Baseline below (replaces the Round-1 update).

**Status:** settled

---

## Vision Baseline (Final after Phase 3)
**Phase:** Phase 3 — post-enrichment re-verification
**Date:** 2026-05-14

**What (expanded):** Argus is a systemd-managed daemon + MCP server with five surfaces (was four; "universal pane tracking" is new):

1. **Session launch wrappers** — `launch_session`, `launch_cc_session` (with role enum: PM/TL/Specialist/Worker), `launch_system_session` (SysAdmin/Security Guard). Wrap existing `launch-*.sh` scripts.

2. **Bash command execution wrapper** — fires commands in a per-session **stateful** dedicated exec pane. Returns `{stdout, stderr, exit_code, duration, command_id, background_pids?}`. Sync for short; async via `command_id` for long. `tail_command(command_id, last_n)` for in-flight progress. `reset_exec_pane(agent_id)` for clean slate. **Interactive command detection** (pattern match + timeout) emits `interactive_blocked` event without auto-recovery. Coexists with CC's built-in Bash tool — Argus is the surface when you want structured output, durability, searchability, async polling, audit trail, or cross-pane execution.

3. **Hybrid state observation with universal tracking** — for **every** pane/window in the isolated tmux socket:
   - **Argus-managed CC sessions:** injected hooks (PreToolUse / PostToolUse / Stop / UserPromptSubmit / Notification / TodoWrite mirror) POST state over Unix socket; `pane_tty` + `ps -t` for liveness. State source-of-truth hierarchy: OS authoritative for liveness, hooks authoritative for semantic. Disagreement >5s emits `state_diverged`. Hooks drift (`hooks_missing`) detected periodically. Snapshots auto-captured on stall.
   - **Non-Argus bash panes:** classified `present:user-interactive`; expected behavior, no flag.
   - **Non-Argus CC sessions:** classified `present:rogue`; direct notify to CEO; CEO decides close-relaunch or leave-standing.
   - State exposed as MCP Resources.

4. **Lifecycle management** —
   - `close_session` (process-group kill via setsid + `kill(-pid)`)
   - `interrupt_session` (Ctrl+C)
   - **Primary-lock** with TTL'd heartbeat + cryptographic break-glass admin CLI (`argus-ctl release-primary --token <X>`)
   - **Stalled-state detection** (Stop hook + in-progress tasks + no follow-up within 60s; role-dependent semantics — PM/TL/Specialist/Worker default to stalled, CEO defaults to idle); no auto-recovery, supervisor decides; **auto-captures forensic snapshot** on stall
   - **Yield + reclaim** ("Take the Wheel") for interactive passthrough situations
   - **Hermes inbox wrapping** (Hermes notifies Argus on send/read; Argus exposes as resource)
   - **Buffer explorer** (`search_buffer`, `subsearch_buffer`)
   - **Background process tracking** (`background_pids` on command result + resource view)
   - **Daemon restart reconciliation** (SQLite-persisted registry; walk + re-check on restart; emit `daemon_restarted`)

5. **Cross-session access control** — parent→child transitive (CEO sees down whole tree; PM sees its TL fleet) + peer-read only (PMs read peer state but can't act on peers). Primary is super-admin.

**v1 scope discipline:** Argus is still a thin lens over tmux + bash execution; not a Hermes/Sentinel/Aletheia replacement; not a registry (registry absorption deferred to v3 gated on Hermes simplification). The bash-wrapper and the universal-tracking surfaces are *active observation*, not *active orchestration* — Argus doesn't make policy decisions, it surfaces signals and lets the supervisor (CEO / PM) decide.

**Why (unchanged from Phase 2):** Today CEO, PMs, and TLs behave like sysadmins — parsing ANSI scrollback, remembering session lists, babysitting launch scripts, parsing Bash tool output as raw text. The 2026-05-13 PM-Hermes incident exposed the post-tool-error idle drop as invisible to existing monitoring. The load-bearing value is **structured determinism**: orchestrator sessions consume typed JSON state and structured command results instead of parsing terminal output by eye. Primary-lock with break-glass solves CEO-crash orphaning.

**How used (expanded — now 11 scenarios):**
1. CEO launches a PM via `launch_cc_session(role="PM", parent_agent_id="ceo-1", ...)` — wraps `launch-pm-hermes.sh`; structured response.
2. PM runs a build: `run_command(directory, "npm run build")` — structured result; clean exec pane.
3. PM runs a long compile: `start_command("pytest")` returns `command_id`; CEO `tail_command(command_id, 50)` for progress; polls final result on completion.
4. CEO queries `mcp://sessions/pm-foo` for state; replaces `capture-pane` + regex.
5. PM hits post-tool-error idle drop; Argus detects `stalled`; auto-captures forensic snapshot; emits `on_session_stalled` → Hermes-notify CEO; CEO reviews snapshot + decides recovery.
6. CEO crashes; primary-lock won't release; Kyle uses `argus-ctl release-primary --token <X>` to break the lock.
7. CEO inspects scrollback via `search_buffer(agent_id, "ERROR")` — only matching lines + context.
8. CEO queries `mcp://sessions/pm-foo/inbox` for Hermes message read-status.
9. **PM's `run_command` hits a `Password:` prompt** — Argus detects after threshold, emits `interactive_blocked` → Hermes-notify supervisor → supervisor decides input/kill.
10. **A merge conflict needs human resolution in PM-Hockey's pane** — CEO calls `yield_session("pm-hockey", "merge conflict resolution")`; Kyle attaches via tmux, resolves the conflict, runs `argus-ctl reclaim-session pm-hockey`; PM resumes with hooks active.
11. **Kyle launches a rogue CC window** for ad-hoc work without going through Argus — Argus detects, classifies `present:rogue`, direct-notifies CEO; CEO sees it and decides "fine, leave it" or "close it, it shouldn't be there."

**User confirmed:** *PENDING — supersedes Round-1 baseline; see updated baseline below*
**Status:** *superseded by Round-2 baseline below*

---

## Vision Baseline (Final — Phase 3 exit)
**Phase:** Phase 3 — final post-enrichment baseline (Round 2)
**Date:** 2026-05-15

**What (Argus = lens + extensible platform; v1.5 ships first plugin):**

**Argus v1 = Core Lens + Extensible Platform** with these surfaces:

1. **Session launch wrappers** — `launch_session`, `launch_cc_session` (role enum: PM/TL/Specialist/Worker), `launch_system_session` (SysAdmin/Security Guard). Wrap existing `launch-*.sh` scripts. Auto-claim the tmux session they spawn into (or create + claim a new one with `new_tmux_session=true`).

2. **Bash command execution wrapper** — fires commands in per-session **stateful** dedicated exec pane. Returns `{stdout, stderr, exit_code, duration, command_id, background_pids?}`. Sync for short; async via `command_id` for long. `tail_command(command_id, last_n)` for in-flight progress. `reset_exec_pane(agent_id)` for clean slate. **Interactive command detection** emits `interactive_blocked` event without auto-recovery. Coexists with CC's built-in Bash tool — Argus is the surface for structured/durable/searchable/async output or cross-pane execution.

3. **Universal pane tracking within claimed sessions** — for every pane/window in CLAIMED tmux sessions only:
   - **Argus-managed CC sessions:** injected hooks (PreToolUse / PostToolUse / Stop / UserPromptSubmit / Notification / TodoWrite mirror) POST state over Unix socket; `pane_tty` + `ps -t` for liveness. Layered source-of-truth: OS for liveness, hooks for semantic; disagreement >5s → `state_diverged` event. Hooks-drift detection (`hooks_missing`). Auto-snapshot on stall.
   - **Non-Argus bash panes (within claimed sessions):** classified `present:user-interactive`; expected, no flag.
   - **Non-Argus CC sessions (within claimed sessions):** classified `present:rogue`; direct-notify CEO; CEO decides close-relaunch or leave-standing. Security signal for unauthorized CC inside the orchestration boundary.
   - State exposed as MCP Resources.
   - **Unclaimed tmux sessions are completely invisible** — Kyle's personal tmux sessions stay outside Argus' world. The "managed CC spawns rogue tmux session" gap is acknowledged and accepted.

4. **Lifecycle management** —
   - `close_session` (process-group kill via setsid + `kill(-pid)`)
   - `interrupt_session` (Ctrl+C)
   - `compact_session(agent_id)` — sends `/compact` to any session
   - **Primary-lock** with TTL'd heartbeat + cryptographic break-glass admin CLI
   - **Stalled-state detection** with auto-captured forensic snapshot; no auto-recovery, supervisor decides
   - **Yield + reclaim ("Take the Wheel")** for interactive passthrough (merge conflicts, OAuth flows, etc.)
   - **Hermes inbox wrapping**
   - **Buffer explorer** (`search_buffer`, `subsearch_buffer`)
   - **Background process tracking**
   - **Daemon restart reconciliation** (SQLite-persisted registry rebuilt + state=`unknown` until next hook)
   - **Claimed-session model** for tmux scoping (replaces D8's isolated socket)

5. **Cross-session access control** — parent→child *transitive* (CEO sees down whole tree) + peer-read at same level (peers can read but not act). Errands and other plugin-spawned sessions are excluded from peer-read (parent-only visibility for scratch workforces).

6. **First-class plugin architecture** — Argus core ships with a formal plugin API:
   - Plugin registration + lifecycle (load / init / shutdown / error)
   - SQLite schema isolation (per-plugin namespaced tables)
   - MCP tool/resource extension points (plugins register new tools, resources, hook handlers)
   - Plugin permission boundaries respect Argus' cross-session perms model
   - **First plugin (v1.5): Workforce subsystem (Errand)**

**Argus v1.5 = Workforce Subsystem (first plugin, Errand only):**

7. **Errand surface** — replaces CC's Agent tool (becoming API-billed). Spawns full CC sessions (NOT `-p` mode):
   - `dispatch_errand(prompt, parent_agent_id, ...)` — fire-and-forget; auto-spawns into a per-parent hidden claimed tmux session (e.g., `ceo-errands`); auto-closes on idle-after-completion
   - `kill_errand(id)` / `compact_errand(id)` (alias of `compact_session`)
   - Resources: `mcp://errands`, `mcp://errands/{id}` — scoped per permission model (parent-only + recursive for CEO)
   - **Close-on-idle:** Stop hook + zero in-progress tasks + threshold (default ~30s, configurable) → auto-close. Belt-and-suspenders: errand-instructions tells errand to send "complete" message to parent as last act; first-to-fire wins.
   - **First-fire instruction injection:** `UserPromptSubmit`-on-first-event hook side-loads `errand-instructions.md` as user-message prefix. Avoids parent-cwd CLAUDE.md collision.
   - **Visibility:** parent-only; not visible to peers.
   - **Naming:** Crew / Crewmate / Errand (user-facing); Greek formal types in docs.
   - **Crew/Crewmate (named multi-member teams) deferred to v2.**

**Argus v3 (gated):** Registry absorption from Hermes — only if Hermes simplification efforts land separately. Until then, Argus is a lens + workforce platform, NOT a registry.

**Why (expanded):** Original brainstorm motivations stand — structured determinism (CEO consumes JSON state, not ANSI scrollback), CEO-crash-orphan solution (primary-lock + break-glass), 2026-05-13 PM-Hermes incident (post-tool-error idle drop). **Newly added (2026-05-15):** the Anthropic announcement that Claude Code's Agent tool will move to API per-token billing — this is acutely cost-painful for Kyle's existing subagent-driven workflow, and Argus' workforce subsystem (Errand) directly fills the vacuum by spawning full CC sessions instead of API-billed subagents.

**Scope discipline:** v1 is much bigger than the brainstorm's "1-3 days for a competent PM with a TL" estimate (which assumed lens-only). v1 now adds the plugin architecture as a first-class concern. v1.5 adds the workforce subsystem as the first plugin. Crew/Crewmate explicitly deferred to v2. Registry absorption explicitly deferred to v3 gated on Hermes simplification.

**How used (12+ scenarios):** All previous scenarios + new ones for v1.5:
12. **Replacing the CC Agent tool:** PM-Hockey calls `dispatch_errand("summarize the last 50 commits in this repo and produce a 200-word writeup", parent_agent_id="pm-hockey")`. Argus spawns a full CC session in `pm-hockey-errands` tmux session, injects errand-instructions on first prompt, the errand runs the task and sends "complete: <result>" message back to PM-Hockey via Hermes, then auto-closes on idle. PM-Hockey gets the result without the API-billing cost or losing its own context window.
13. **Plugin extensibility:** A future plugin (Kyle has others in mind) registers via the v1 plugin API, adds its own MCP tools/resources, has isolated SQLite tables, and integrates with Argus' core hooks/permission model without touching Argus core.
14. **Per-session compaction:** CEO observes PM-Hermes is at 85% context via `mcp://sessions/pm-hermes`; calls `compact_session("pm-hermes")` to send `/compact`. PM-Hermes compacts in-place; CEO continues coordinating.

**User confirmed:** yes (2026-05-15)
**Status:** settled

---

## Topic Map
**Phase:** Phase 4 — Broad Design Scoping
**Date:** 2026-05-15
**Scoping questions asked:** 1 (plugin categories — answered with 4 additional plugin types beyond workforce)
**Complexity:** 10 topics spanning multiple systems (Argus core / plugin platform / workforce / Hermes integration / Sentinel coordination). Session-split option offered per skill threshold; user chose to proceed as one design.

**Plugin categories elicited from Q1 (informs topics 6, 7):**
- A. Tool/resource registration (Errand baseline)
- B. Lifecycle event handlers (registry-hook plugins)
- C. Behavior modifiers / middleware (bash output parsing, ralph-loop replacement)
- D. Tmux session managers (workforce, future Crew)
- E. System-integration / replacement (Hermes-as-plugin)
- F. Hook injection into managed CC sessions (Errand's first-fire instruction injection)

**Architectural implications captured:**
- Argus core is MINIMAL — only daemon infrastructure, claim model, state observation, bash wrapper primitive, primary-lock are immutable core. Everything else is pluggable.
- Ralph-loop-replacement plugin requires an "inject input" capability that doesn't exist in current design; Phase 5 will decide on `inject_message(agent_id, content)` tool vs Hermes-routed alternative.
- Hermes-as-plugin migration confirms major systems can be plugins — plugin dependency graph + priority ordering become real concerns.

**Areas to explore in Phase 5:**

**Core Argus (v1):**
1. **Daemon foundation** — language/runtime, MCP transport, systemd integration, on-disk schema (SQLite tables, plugin-namespaced isolation, retention buckets, WAL semantics)
2. **Hook injection + state observation + claimed-session model** — settings.json injection mechanism (brick-wall interop), hook event taxonomy implementation, layered OS/hook source-of-truth, hooks-drift detection, claim/release lifecycle, daemon-restart reconciliation, universal-pane classification within claimed sessions
3. **Bash exec wrapper** — per-session exec pane spawn/lifecycle, stateful env tracking, command_id machinery, sync/async/tail, interactive detection heuristics, background process tracking, signal handling
4. **Lifecycle primitives** — close (graceful + process-group kill), interrupt, compact_session, yield/reclaim, stalled-detection-with-autopsy, primary-lock with heartbeat + break-glass token
5. **Cross-session permission enforcement** — transitive parent walking, peer-read mechanism, plugin permission model, scope enforcement at resource handler level

**Plugin platform (v1 — first-class):**
6. **Plugin architecture core** — loading model (separate process? in-daemon module? embedded interpreter? Wasm? sub-MCP server?), registration API, plugin lifecycle (load/init/shutdown/error), dependency graph + priority/initialization ordering, failure isolation
7. **Plugin extension points** — Categories A-F; tool/resource registration, event handler registration, hook-injection coordination, behavior-modifier middleware semantics, schema isolation; resolves the "inject input capability" question

**v1.5 plugin:**
8. **Workforce subsystem (Errand plugin)** — exercises v1 plugin API as the reference plugin; per-parent hidden tmux session, dispatch flow, first-fire instruction injection (Category F), close-on-idle (Category B + Hermes complete-message), errand-specific permission model

**Integration + sequencing:**
9. **Hermes integration contract** — v1 contract (admin socket protocol, message-event types, inbox tracking, errand-complete event), forward-looking design that doesn't lock out Hermes-as-plugin migration
10. **Deployment + rollout sequencing + open items** — resolves brainstorm Open Items 4 (resource subscription semantics), 5 (permission-prompt Sentinel coexistence), 6 (Sentinel handoff timing), 7 (stalled threshold tuning); v1 → v1.5 → v2 timing; migration from current `launch-*.sh` scripts to Argus-wrapped versions

**Phase 5 ordering (waterfall, dependency-driven):** 1 → 2 → 3 → 4 → 5 → 6 → 7 → 9 → 8 → 10. Daemon foundation first (sets language/runtime that everything depends on); workforce (8) after plugin platform (6, 7) AND Hermes integration (9) since Errand depends on both; deployment/sequencing last.

**User confirmed coverage:** yes (proceed as one design)
**Status:** confirmed

---

## Research: Topic 1 — Daemon Foundation (Dual-Plane Sub-process Architecture)
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15

**Question:** What's the right architecture for a Python systemd daemon that (a) exposes an MCP server to CC clients, (b) supports first-class plugin architecture with cross-language plugins (Hermes is Rust), (c) avoids per-session wrapper/sidecar processes, (d) handles plugin lifecycle/middleware/event subscription/hook coordination cleanly?

**Tools used:** mcp__gemini__gemini-brainstorm (2 rounds; consensus score 10), mcp__gemini__gemini-search (CC HTTP/SSE MCP transport support verification)

**Findings:**

1. **Pure MCP plugin model is fatally flawed** — MCP is an LLM-tool protocol, not a host-plugin lifecycle protocol. Categories B (events), C (middleware), D (tmux orchestration), E (system integration), F (hook injection) cannot be cleanly expressed in MCP without bastardizing the standard.

2. **In-process Python modules ruled out** — Python's `importlib.reload` is leaky for stateful plugins; rogue plugins block the asyncio event loop; cannot accommodate Rust (Hermes). All plugins must be sub-processes.

3. **Wasm ruled out** — Hermes' ZeroMQ dependency makes a Wasm rewrite a non-starter (WASI libzmq support is brittle for complex C bindings).

4. **Dual-plane sub-process architecture is the right model:**
   - **Control Plane (ZeroMQ over Unix Domain Sockets):** plugin lifecycle, event pub/sub, middleware req/rep, tmux orchestration requests, hook-injection payload registration, dependency/priority. ZeroMQ chosen for three independent reasons: (a) Hermes already speaks it natively — migration becomes thin adapter, not rewrite; (b) pub/sub maps onto event broadcasting (Category B); (c) req/rep maps onto middleware interception (Category C).
   - **Tooling Plane (standard MCP):** Category A only (tool/resource registration). Each plugin runs its own MCP server (via official SDK in its language). Argus aggregates capabilities and exposes them as part of its unified MCP surface. Argus does shallow JSON-RPC envelope inspection (parse method + tool name only), validates against cross-session permission model (Topic 5), forwards raw payload bytes to plugin's MCP server. Avoids "aggregator bottleneck" trap.

5. **HTTP MCP transport eliminates per-session processes** — Claude Code supports `"type": "http"` and `"type": "sse"` in `.mcp.json` natively (since mid-2025; Anthropic prefers streamable HTTP). This means Argus can expose a single MCP-over-HTTP endpoint on localhost, and each CC session points to the same URL with session identity passed via HTTP headers (`X-Argus-Agent-Id` + per-session ephemeral token `X-Argus-Token` injected by Argus' launch tool when writing `.mcp.json`). Zero wrapper/sidecar processes per session. This is the unlock that makes Kyle's "no wrapper" vision architecturally clean — Hermes' current per-session sidecar architecture was forced by stdio-only MCP support at the time it was built.

6. **Operational primitives (design-level):**
   - Process supervisor runs in a dedicated OS thread (not asyncio loop) — owns `waitpid`, heartbeats, SIGKILL authority. Survives async-loop stalls.
   - Linux `pdeathsig` on plugin spawn — prevents orphan plugins if Argus is OOM-killed.
   - Per-plugin SQLite in WAL mode with `busy_timeout=5000` — concurrent reads/writes during hot-reload resolve natively. SIGKILL after timeout on drain hang.
   - Hot-reload: SIGTERM → plugin enters drain state (stops accepting new requests, flushes to SQLite) → new plugin spawn → health-check pass → route swap → flush queued requests.
   - systemd `sd_notify` for daemon-ready signaling. Argus is Type=notify. Plugins are NOT systemd services — Argus is their supervisor.
   - Token lifecycle: per-session ephemeral token issued at session launch, stored in tmpfile readable only by session's process, expired on session close (standard short-lived bearer-token pattern).

**Decision:**

**Argus v1 daemon architecture:**
- **Language:** Python (matches Aletheia + Anthropic MCP SDK ecosystem; validated by research)
- **MCP exposure to CC:** HTTP transport on localhost (recommend TCP localhost with token auth; UDS-HTTP as a v2 hardening option). Single Argus endpoint. Session identity via HTTP headers (`X-Argus-Agent-Id`, `X-Argus-Token`). Tokens issued by Argus at session launch time, written into `.mcp.json` by the launch tool.
- **Plugin loading model:** Dual-Plane Sub-process Architecture
  - Control Plane = ZeroMQ over Unix Domain Sockets; payloads as JSON validated by Pydantic (Python) / Serde (Rust)
  - Tooling Plane = standard MCP per plugin's own MCP server; Argus is a shallow-inspecting MCP router/aggregator
- **Process supervisor:** Dedicated OS thread (`threading.Thread`), separate from asyncio event loop; owns plugin process lifecycle (spawn, waitpid, heartbeats, SIGKILL)
- **On-disk schema:** Argus core SQLite (registry, claim list, session state records, retention buckets per D17). Per-plugin SQLite for plugin-owned state. All SQLite in WAL mode with `busy_timeout=5000`.
- **Plugin spawn:** asyncio.subprocess + Linux `pdeathsig` (PR_SET_PDEATHSIG) for orphan prevention.
- **systemd integration:** Argus runs as `Type=notify` service with `sd_notify` for ready signaling. Plugins are NOT independent systemd services.
- **No per-session processes:** the current Hermes sidecar architecture is fully replaced by the HTTP-transport model. After Hermes-as-plugin migration, sidecars disappear entirely.

**Implications for other topics:**
- **Topic 2 (state observation):** session identity comes from HTTP header, validated at every MCP call before resource access.
- **Topic 5 (cross-session permission enforcement):** enforcement happens in the shallow-inspection layer of the MCP router, BEFORE forwarding to plugins.
- **Topic 6 (plugin architecture core):** the dual-plane model IS the plugin architecture; Topic 6's research will focus on the specific Control Plane RPC schema (lifecycle methods, event types).
- **Topic 7 (plugin extension points):** Categories A-F all expressible in the dual-plane model; Topic 7 will detail each category's specific protocol/handler pattern.
- **Topic 9 (Hermes integration):** Hermes wraps as a Rust adapter listening on the Argus control plane (ZMQ topics), no rewrite of Hermes core; per-session sidecar deprecation path becomes part of v2 Hermes-as-plugin migration.

**Arranger note:** PARTIAL — design-level choices VERIFIED (Python + dual-plane + HTTP transport + threaded supervisor + per-plugin SQLite WAL + pdeathsig + sd_notify); Arranger should verify (a) exact MCP HTTP transport library to use on the Argus side (anthropic mcp SDK has multiple options), (b) specific ZeroMQ Python library (pyzmq) version compatibility with Rust zmq crate, (c) exact threading model interop with asyncio (Python 3.11+ recommended), (d) whether TCP localhost or UDS-HTTP is supportable by current Anthropic MCP SDK client implementations for both authentication and transport reliability.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 2 — Hook Injection + State Observation + Claimed-Session Model
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** The brainstorm + Phase 3 vision establishes the bulk of this topic. Phase 5 settles the remaining open mechanics:

1. **Hook injection mechanism: prefix-named hooks** — Argus' injected hooks are named with the `argus-` prefix (e.g., `argus-pre-tool-use`, `argus-stop`, `argus-tool-pre`, `argus-tool-post`, `argus-user-prompt-submit`, `argus-notification`, `argus-todo-mirror`). Argus only reads/writes entries matching this prefix; user-defined hooks (any other name) are untouched. Drift detection runs by scanning settings.json for missing `argus-` entries and re-injecting on detect. No CC schema dependency beyond what CC already supports for named hooks. Resolves brainstorm Open Item 2.

2. **Hook POST transport: HTTP to Argus main endpoint, separate path** — Hooks POST to `http://localhost:<port>/hooks/event` on the same HTTP server that serves MCP (per Topic 1). Hook commands are `curl` one-liners. Each hook command includes the session's `X-Argus-Token` (from the per-session token issued at launch) for auth. Unifies transport surface; reuses Topic 1's auth model.

3. **Classification logic for non-Argus panes within claimed sessions:**
   - Argus runs `ps -o pid,cmd -t <pane_tty>` to get the pane's foreground process
   - Pattern match against configurable lists:
     - CC patterns: `claude`, `node.*claude` (variants per CC install method) → classify as `present:rogue` → direct-notify CEO (per Phase 3)
     - Shell patterns: `bash`, `zsh`, `fish`, `sh` → classify as `present:user-interactive` (no flag — expected behavior)
     - Other: classify as `present:unknown` (logged but no notify; future research if patterns emerge)
   - Pattern lists are config-driven per D17 (`classification_patterns.cc`, `classification_patterns.shell`)

**User verbatim:** "option one" (prefix-named hooks); "HTTP to Argus main endpoint" (hook transport); classification logic accepted-as-recommended without modification.

**User context:** This topic was largely settled by brainstorm D9/D10 + Phase 3 vision; Phase 5 just sharpened the three mechanics above. Kyle expressed no additional concerns or refinements.

**Alternatives discussed:**
- Hook injection: "Argus owns settings.json + user overrides merge file" (rejected — adds new convention for user customization), "sentinel-key bounded region" (rejected — requires CC schema verification that nested-key hooks work), "punt to Arranger" (rejected — design-level mechanism affects how the brick-wall invariant is maintained)
- Hook transport: "dedicated UDS" (rejected — less portable command tooling), "both HTTP + UDS" (rejected — surface bloat for v1)

**Implications for other topics:**
- **Topic 4 (lifecycle primitives — stalled detection autopsy):** the snapshot mechanism reads from hooks state plus pane content via `tmux capture-pane`; consistent with this topic's `argus-stop` hook firing.
- **Topic 5 (cross-session permissions):** hook POST endpoint validates the session token against the claimed agent_id before accepting the state update; prevents spoofed hook events.
- **Topic 10 (deployment / open items):** Open Item 2 (hook injection mechanism) is resolved here.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 3 — Bash Exec Wrapper
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** Seven design-level patterns for the bash exec wrapper (Arranger picks specifics):

1. **Exec pane spawn timing: lazy** — created on first `run_command` call. Pane persists for session lifetime once spawned.
2. **Command queueing: serial per session** — concurrent calls against the same session's exec pane are queued. For parallelism, callers use multiple `start_command` (async).
3. **Output capture: sentinel-bracketed via `tmux pipe-pane`** — pre/post sentinel markers around each command; pipe-pane streams pane output to per-command file; Argus extracts bracketed region. Exit code captured via explicit `echo $?` between sentinels. Pattern proven by bnomei/tmux-mcp.
4. **PWD/env tracking: explicit echo after each command** — appends `printf "__ARGUS_PWD=%s\n" "$PWD"; printf "__ARGUS_ENVHASH=%s\n" "$(env | sha256sum)"` to exec stream. Portable across shells.
5. **Interactive detection: config-driven pattern + threshold** — patterns like `Password:`, `[y/N]`, `(continue)`, `Enter passphrase`; default 15s no-output threshold. Both configurable per D17.
6. **Signal handling:** `cancel_command(command_id)` → SIGTERM → SIGKILL after 5s. `interrupt_session(agent_id)` → Ctrl+C to CC pane (not exec pane). `close_session` reuses D11 process-group kill.
7. **Output truncation: default 500 lines** with `output_truncated: true, total_lines: <n>` indicator; full output via `tail_command` / `mcp://commands/{id}/full_output`.

**User verbatim:** "Yes — settle all 7 as recommended"

**Alternatives discussed:** Eager exec pane spawn (rejected — wasted panes), concurrent queueing (rejected — bash unsafe), shell-prompt parsing for PWD (rejected — fragile), Arranger punt (rejected — design-level patterns affect API contract).

**Implications for other topics:**
- **Topic 4 (autopsy snapshots):** sentinel-bracketed capture pattern reused for forensic pane content capture.
- **Topic 7 (plugin extension points):** Category C behavior modifiers (bash output parsing plugins) hook into the post-capture stage of run_command — interception point lives between output capture and response return.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 4 — Lifecycle Primitives
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** Five design-level mechanic settlements (resolves Open Item 7):

1. **Primary-lock heartbeat:** primary calls `argus_heartbeat()` MCP tool every 10s (configurable); TTL = 30s (3 missed); payload `{agent_id, ts, sequence_no, last_hook_event_id?}`; on takeover attempt, Argus runs final liveness check (`ps -t pane_tty` for primary's session) before releasing — defense-in-depth.

2. **Break-glass token:** cryptographically random (32+ bytes), generated at install (`argus-ctl init`) or rotation (`argus-ctl rotate-break-glass-token`). Stored sha256-hashed in Argus SQLite; plaintext in `/etc/argus/break-glass.token` mode 0400 owned by root/argus-admin. Never logged. Rotation invalidates immediately.

3. **Stalled-detection thresholds (resolves Open Item 7):**
   - PM = TL = Specialist = Worker = 60s default
   - Errand = N/A (uses close-on-idle per Phase 3 workforce design)
   - CEO = off (defaults to idle per D23)
   - Globally configurable + per-role overridable + per-session overridable (via Aletheia status field)
   - Tuning visibility in lifecycle-event-log for primary to spot false-positives

4. **Autopsy snapshot contents:**
   - Last ~200 lines from `tmux capture-pane -p -S -200 -t <pane>`
   - last_tool_result (PostToolUse) + current_tool (PreToolUse, if any)
   - Pending TodoWrite mirror state
   - Last ~10 hook events
   - detected_at timestamp + snapshot_id
   - Path: `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json`
   - Resource: `mcp://sessions/{agent_id}/stalled-snapshots/{snapshot_id}`

5. **Yield/reclaim semantics:**
   - `yield_session(agent_id, reason)`: primary-only auth (Topic 5); state := `yielded_to_operator`; hook ingestion paused (POSTs accepted with 200 OK but routed to discard queue by default, configurable for buffering); info banner via send-keys; emits `session_yielded` event
   - `argus-ctl reclaim-session <agent_id>`: break-glass auth (same token as primary-release — admin operation); resumes hook ingestion; default discards buffered hooks + emits `yield_period_summary` event with duration and whether post-reclaim ps check shows state change; returns to last-known semantic state or `unknown` if mismatched

**User verbatim:** "Yes — settle all as recommended"

**Alternatives discussed:** Shorter/longer heartbeat (rejected — 10s is industry standard for liveness), token stored only in SQLite (rejected — admin needs out-of-band access if SQLite corrupts), yield uses different auth model from primary-release (rejected — admin operations consolidate on break-glass token; simpler mental model), buffering hook events during yield by default (rejected — defer-to-discard avoids stale-event replay confusion; configurable for those who want buffering).

**Implications for other topics:**
- **Topic 5 (permission enforcement):** the heartbeat tool, yield/reclaim, and break-glass operations have specific role-based authorization requirements that Topic 5 enforces.
- **Topic 8 (workforce/errand):** errand close-on-idle uses the same threshold-config machinery; threshold default lives in errand plugin's config, not the role-table above.
- **Topic 10 (deployment / open items):** Open Item 7 (threshold tuning) resolved here.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 5 — Cross-Session Permission Enforcement
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** Six design-level mechanics for enforcement:

1. **Enforcement location:** Argus' shallow-inspection router (per Topic 1) — runs before any tool/resource handler. Extracts agent_id from X-Argus-Agent-Id header (validated against X-Argus-Token), queries registry for role + parent_id chain, applies permission rules, allows/denies.

2. **Permission rules:**
   - Read ops (resources): caller is ancestor of target OR peer of target OR primary
   - Action ops (modifying tools): caller is ancestor of target OR primary
   - Errand-targeted ops: caller is direct parent OR primary (errands excluded from peer-read per Phase 3)
   - Heartbeat/yield/reclaim/break-glass: primary-only OR break-glass token (per Topic 4)

3. **Transitive parent walking:** registry denormalizes parent_id; ancestor check walks chain upward (depth-bounded at 10); per-request cache; cache invalidated on parent-change events.

4. **Plugin permission inheritance:** plugins NEVER have ambient authority. Every plugin call is on behalf of a specific caller (agent_id flows from CC request through control plane to plugin). Plugin declares `required_relationship` in its registration manifest. Argus enforces BEFORE forwarding. Argus signs/seals caller context so plugins can't tamper.

5. **Resource scoping:** `mcp://sessions` returns sessions visible per permission rules (CEO sees all transitively; PMs see self + descendants + peers + their public state). Errands listed only to direct parent. Plugin-spawned resources follow their declared permission rules.

6. **Permission denial:** MCP error with explicit code + clear message (e.g., "not authorized: caller `<agent_id>` not ancestor of target `<target_id>`"); audit-logged per D17 retention; available via `mcp://lifecycle/log` for primary review.

**User verbatim:** "Yes — settle as recommended"

**Alternatives discussed:** Errand peer-read (rejected per Phase 3 — errands are scratch workforce, not coordination); ambient plugin authority (rejected — security risk); silent denial (rejected — debugging benefit > info-leak risk).

**Implications for other topics:**
- **Topic 6 (plugin architecture core):** plugins declare required_relationship in manifest; Argus enforces.
- **Topic 7 (plugin extension points):** every extension type respects the same permission model — no plugin extension can bypass router enforcement.
- **Topic 9 (Hermes integration):** Hermes-as-plugin operates within this model — message-send permissions follow ancestor/peer rules.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 6 — Plugin Architecture Core
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** Plugin architecture core mechanics:

1. **Plugin manifest format (TOML):** `argus-plugin.toml` per plugin declares plugin metadata (name, version, schema_version), runtime (command, control_socket_name, tooling_mcp_command), capabilities (tools, resources, events_subscribed, events_published), dependencies (required, optional), permissions (required_relationship), lifecycle (priority, restart_policy, max_restart_per_minute).

2. **Discovery & install:** plugins live in `~/.argus/plugins/<name>/` (user-scope) or `/usr/local/argus-plugins/<name>/` (system-scope); Argus scans on startup. CLI: `argus-ctl install-plugin <path-or-url>` (validates + extracts), `argus-ctl list-plugins`, `argus-ctl enable-plugin / disable-plugin`.

3. **Lifecycle state machine:** `discovered → pending → spawning → healthy ⇄ draining → dead` with `failed (backoff)` and `disabled` terminal-ish states.

4. **Dependency graph:** topological sort on startup; cyclic deps = startup error with cycle path; hard deps boot first then dependents; soft deps allow degraded operation; `lifecycle.priority` breaks ties within same dep level.

5. **Failure isolation & restart:** crashes detected via SIGCHLD+waitpid by threaded supervisor (Topic 1); auto-restart with exponential backoff (1s, 2s, 4s, ..., capped at 5min); after `max_restart_per_minute` (default 5/min), mark `disabled` + notify primary; `argus-ctl reload-plugin <name>` clears failed state.

6. **Plugin upgrade:** `argus-ctl upgrade-plugin <name> --to <version>` drains → swaps manifest+code → spawns new → health-checks → route swap → cleanup; schema migrations run on `init` if `schema_version` advanced; rollback via `argus-ctl rollback-plugin <name>`.

7. **Control-plane RPC schema (design-level pattern; Arranger picks wire format):** lifecycle (REGISTER, HEALTH_CHECK, DRAIN, SHUTDOWN), events (SUBSCRIBE_EVENT, UNSUBSCRIBE_EVENT, EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER, MIDDLEWARE_INVOKE, MIDDLEWARE_REPLY); tool/resource forwarding via tooling plane (standard MCP).

**User verbatim:** "Yes — settle all as recommended"

**Alternatives discussed:** YAML/JSON manifest (rejected — TOML's typed value system is friendlier for declarative config), single global plugin dir (rejected — user vs system scope distinction matters for multi-user systems), strict linear restart (rejected — exponential backoff is industry standard).

**Implications for other topics:**
- **Topic 7 (extension points):** extension points are the concrete uses of the RPC schema (events for B, middleware for C, tmux ops for D, hook contributions for F).
- **Topic 8 (workforce/errand):** errand plugin exercises this manifest format as the reference plugin.
- **Topic 9 (Hermes integration):** Hermes-as-plugin migration target uses this manifest; v1 Argus↔Hermes integration uses the existing Hermes admin socket but the control plane RPC schema must accommodate Hermes' eventual migration without breaking changes.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 7 — Plugin Extension Points
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-15
**Category:** decision

**Decided:** Six categories of plugin extension + one important rejection:

**A. Tool/resource registration** — covered by Topic 6 (manifest capabilities + tooling-plane MCP per plugin + Argus aggregator pattern from Topic 1).

**B. Lifecycle event handlers** — plugin subscribes via control-plane `SUBSCRIBE_EVENT`. Argus broadcasts via ZMQ pub/sub. Best-effort fire-and-forget; Argus does NOT block on handler completion. Event taxonomy: `session_start`, `session_close`, `session_stalled`, `session_yielded`, `rogue_found`, `hooks_missing`, `interactive_blocked`, `state_diverged`, `daemon_restarted`, `command_completed`, `errand_*` (from workforce plugin), `argus_heartbeat_missed`. Event payload includes originating agent_id for permission inheritance.

**C. Behavior modifiers / middleware** — plugin registers via `MIDDLEWARE_REGISTER` declaring intercepted operation, pre/post/both, priority. Argus invokes chain synchronously (req/rep). Middleware returns `pass-through` / `modify` / `short-circuit`. Default timeout 1s; on timeout, middleware skipped + audit logged. Example uses: bash output parsing (post-handler `run_command`), ralph-loop replacement (subscribed to state events; routes via Hermes for actions).

**D. Tmux session managers** — Argus control-plane methods: `CLAIM_SESSION(name, claimant)`, `SPAWN_TMUX_SESSION(name, claim_by_caller)`, `RELEASE_SESSION(name)`. Plugin claims respect `ignored_session_patterns`. Plugin-owned sessions appear in registry with `owner_plugin` field; visible per Topic 5 permission rules. Plugin can also claim individual panes within a session.

**E. System-integration / replacement** — no special API. Plugins compose A+B+C+D to provide complete systems (Hermes-as-plugin example). Plugin dependency graph (Topic 6) handles plugin-on-plugin coordination.

**F. Hook injection into managed CC sessions** — plugin declares hooks in manifest `[hook_contributions]` section. Argus aggregates contributions from all enabled plugins when writing `.claude/settings.json` per Topic 2. All contributed hooks use `argus-<plugin_name>-<hook_name>` prefix. Hook commands invoke plugin's handler via control-plane bridge. Same-event conflicts: both run, ordered by plugin priority.

**REJECTED in current form: `inject_input` capability** — Kyle's pushback: Hermes has a more graceful approach than send-keys; route input-injection through Hermes instead. Open investigation note carried to Topic 9 / Topic 10: investigate Hermes' approach; consider an Argus-native equivalent in v2 only if portable. v1 has NO inject_input primitive; plugins needing input-injection use Hermes (Category E system-integration pattern).

**User verbatim:** "Option three, inject_input should use Hermes, Hermes has found a way to do this much more gracefully than send-keys. Leave as open note to inspect the settled Hermes approach and consider building THAT approach into Argus."

**Alternatives discussed:** Categories A-F all accepted as initially designed. `inject_input` default-deny-with-explicit-grant model rejected per Kyle's redirect; Hermes-routed alternative adopted.

**Implications for other topics:**
- **Topic 8 (workforce/errand):** errand instruction injection uses Category F (hook contributions); errand-complete detection uses Category B (subscribes to Hermes message_sent events via Topic 9 integration); errand close-on-idle is a Category B+C combination.
- **Topic 9 (Hermes integration):** new open investigation item — Hermes' graceful input-injection approach — added for v2 consideration.
- **Topic 10 (deployment / open items):** carries the v2-investigation note for input-injection.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 9 — Hermes Integration Contract
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-16
**Category:** decision

**Decided:** Five design-level mechanics:

1. **v1 integration (Hermes as separate orchestrator-daemon service):** Argus connects to existing Hermes admin socket at `ipc:///run/orchestrator/admin.ipc`. Argus subscribes to: `MESSAGE_SENT(msg_id, target, sender, at)`, `MESSAGE_READ(msg_id, read_at)`, `AGENT_REGISTERED`, `AGENT_UNREGISTERED`. Argus exposes Hermes inbox state as `mcp://sessions/{agent_id}/inbox` resource per D19 with fields `{unread, last_sent_at, last_read_at, recent_msg_ids}`. v1 Argus does NOT mediate message sending — Hermes-native `send_message` MCP tool stays on the per-session Hermes sidecar.

2. **Errand-complete event delivery:** Workforce/Errand plugin subscribes (Category B) to Argus' rebroadcast of Hermes `MESSAGE_SENT` events. Plugin filters for: sender is errand + recipient is errand's parent + content matches completion pattern (e.g., `^complete:`, configurable). Match triggers close-on-idle. Defense-in-depth complement to Stop-hook-based close-on-idle (Phase 3 workforce design).

3. **Forward-looking design for v2 Hermes-as-plugin (no v1 commitment):** Argus' control-plane RPC schema (Topic 6) is rich enough to absorb Hermes' admin commands cleanly. Hermes' eventual plugin manifest: no required deps; capabilities tools `["send_message", "schedule_message", ...]`; capabilities events_published `["message_sent", "message_read", "agent_registered", ...]`; lifecycle priority 1000 (high). Migration path: v1 = separate orchestrator-daemon + per-session sidecars + Argus consumer. v2 = Argus spawns Hermes as plugin child, orchestrator-daemon systemd service deprecates, sidecars deprecate. Sessions launched post-v2 use Argus-only MCP endpoint; existing sessions keep working until relaunched.

4. **Open investigation note (carried from Topic 7):** Investigate Hermes' graceful input-injection mechanism (deferred to Arranger / Phase 5 design-time sub-task). Document how Hermes wakes idle sessions and delivers content (likely ZMQ-signal + session-side polling + Hermes wake-pump combination); assess portability to Argus-native primitive. **If portable, build Argus-native equivalent in v2 only.** v1 behavior: plugins needing input-injection use Hermes' existing tools.

5. **Tools Argus does NOT expose in v1:** no `send_message_via_argus` (Hermes owns messaging), no `inject_input` (rejected in Topic 7), no `force_wake` (Hermes domain). Argus is consumer + state aggregator for Hermes events in v1.

**User verbatim:** "Yes, with a couple notes I want placed either in-line appropriately or at the TOP of the doc(not bottom) so Arranger can have them top-of-mind while reading. 1. Argus must support zsh as well(it's what I use, not bash) 2. We are going to use the html doc design format found in ~/Projects/kyle-projects/skills-work/elevated-stage/dramaturg/docs/working/html-upgrade/ for the review process"

**User context:** Kyle's two top-of-doc notes are captured in the journal's "⚠️ Top-of-Doc Notes (Read FIRST — Arranger directives)" section at the top of this file. Both notes will also be carried into the final design doc (Phase 8) at its top.

**Alternatives discussed:** Argus exposes some Hermes-native messaging tools in v1 (rejected — would force v1 Argus to know Hermes' message protocol details, increasing coupling). Skip the forward-looking design (rejected — v1 control-plane schema needs to anticipate v2 migration to avoid breaking changes later).

**Implications for other topics:**
- **Topic 8 (workforce/errand):** errand close-on-idle uses Hermes message_sent events per #2 above.
- **Topic 10 (deployment / open items):** carries the Hermes graceful-input-injection v2 investigation note; carries the v2 Hermes-as-plugin migration plan.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 8 — Workforce Subsystem (Errand Plugin)
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-16
**Category:** decision

**Decided:** Workforce/Errand plugin (v1.5) design:

1. **Manifest (reference plugin for the v1 plugin platform):** `name="workforce"`, capabilities tools `["dispatch_errand", "kill_errand", "compact_errand"]`, resources `["mcp://errands", "mcp://errands/{id}", "mcp://errands/{id}/output"]`, events_subscribed `["message_sent", "session_stalled", "session_close"]`, events_published `["errand_dispatched", "errand_completed", "errand_failed", "errand_auto_closed"]`, dependencies.required `["hermes"]` (v1: virtual "hermes-events" integration; v2: literal plugin dependency), required_relationship `"ancestor_of_target | primary"`, hook_contributions `user_prompt_submit_first_fire = "errand-instruction-injector"`.

2. **Dispatch flow:** parent calls `dispatch_errand(prompt, parent_agent_id, extra_args?)` → permission check (caller is parent OR primary) → plugin checks/creates per-parent hidden tmux session (`<parent_agent_id>-errands`, auto-claimed) → spawns CC session via Argus' `launch_cc_session` (role=`Errand`) → Argus injects hooks per Topic 2 (`argus-workforce-*` prefix per Topic 7 Category F) → first `UserPromptSubmit` hook fires → plugin returns augmented prompt → CC session treats injected instructions as primary rules → returns `{errand_id, agent_id, status: "dispatched"}` to caller.

3. **Instruction injection uses `@<absolute_path>` syntax** — the first-fire UserPromptSubmit hook prepends `@/home/claude/Projects/argus/instructions/errand-instructions.md\n\n<original user prompt>` (or equivalent). The `@` prefix forces CC to read the full file into context, preventing spot-reading by lazy or context-conscious errand workers. **Important: errand-instructions.md content must be fully ingested by the errand, not partially scanned.**

4. **Dual close-on-idle signals (first-to-fire wins):**
   - **Signal A — Stop hook + idle:** plugin subscribes to `session_stalled` events; errand-specific threshold default 30s after Stop with zero in-progress TodoWrite tasks → close errand via `close_session` (process-group kill per D11)
   - **Signal B — completion message:** plugin subscribes to `message_sent` events from Hermes integration per Topic 9; filters for sender=errand + recipient=errand.parent + content matching `^complete:` (configurable pattern) → close errand
   - Emits `errand_completed` (signal B fired) OR `errand_auto_closed` (signal A fired) for parent awareness

5. **Permission model (parent-only visibility per Phase 3):** `mcp://errands` returns only errands where caller is direct parent OR primary. Peer-read explicitly NOT supported (errands are scratch workforce, not coordination targets). Resource handler filters registry against caller's agent_id.

6. **Errand instructions file location:** canonical `~/Projects/argus/instructions/errand-instructions.md` (path configurable in plugin config). Content sketch in Arranger Notes; actual content authored at implementation time. Topics covered: single-task workload, Hermes message to parent on completion, no sub-errand spawning, no extended back-and-forth with user.

7. **Per-parent hidden tmux session naming + cleanup:** session named `<parent_agent_id>-errands` (e.g., `ceo-errands`, `pm-aletheia-errands`). Stays claimed for parent's lifetime (NOT killed on last errand exit — kept ready for next dispatch). On parent's close, Argus cascading close handler kills the errands session.

8. **Retention (per D17 retention buckets):** Active errand records live indefinitely while running. Completed errand records retained 4 hours (same bucket as command-result history). Failed errand records retained 15 days (same bucket as autopsy logs — primary needs failure forensics).

**User verbatim:** "Yes, that looks good. Also note that I would like the '@' symbol used to inject our instructions.md files. The '@' prefix followed by the absolute file location forces the entirety of the file into context and prevents the session from spot-reading it. Important for our instructions which should not be spot-read by lazy or context-concious errand worker"

**Alternatives discussed:** Single close-on-idle signal (rejected — defense in depth requires both); kill errands session on last errand exit (rejected — re-spawn overhead would slow burst dispatching); peer-read of errands (rejected per Phase 3 design discipline).

**Implications for other topics:**
- **Topic 10 (deployment / open items):** carries the `@`-prefix instruction-injection requirement; carries the errand-instructions.md authorship task.

**Status:** settled
**Supersedes:** —

---

## Decision: Topic 10 — Deployment + Rollout Sequencing + Open Items
**Phase:** Phase 5 — Approach Loop
**Date:** 2026-05-16
**Category:** decision

**Decided:** Seven settlements covering remaining brainstorm open items + sequencing:

1. **Resource subscription semantics (resolves Open Item 4):** v1 implements basic MCP `resources/subscribe` for actively-processing sessions wanting change notifications. Idle-waking via subscription is explicitly NOT a goal — that's Hermes' wake-pump domain. Documented limitation. Standard MCP SDK subscription support suffices; no special daemon machinery.

2. **Sentinel permission-prompt coexistence (resolves Open Item 5):** Sentinel keeps permission-prompt handling in v1; Argus does NOT take over force-submit-after-30s. Argus' send-keys (close_session `/exit`, yield/reclaim banner, compact_session `/compact`) follows existing `#SEND-KEYS` tag invariant so Sentinel can identify and not interfere. Long-term: Argus' interactive-detection (Topic 3) might subsume permission-prompt case in v2+, gated on stability.

3. **Sentinel handoff sequencing (resolves Open Item 6):** Argus v1 ships → stalled-detection verified on real sessions for ≥1 week → CEO retires Sentinel's pane-content stalled-pattern-detector. Sentinel's memory-injection layer stays permanently (defense in depth). Sentinel's permission-prompt + crashed-shell-on-foundation-paths continue unchanged. Do NOT couple Sentinel retirement with Argus v1 ship; separate cleanup task post-stability-proof.

4. **v1 → v1.5 → v2 → v3 sequencing:**
   - v1 (Argus core): Topics 1-7 + Topic 9 v1 integration. Lens + bash exec + lifecycle + claim + cross-session perms + first-class plugin platform + Hermes consumer integration.
   - v1.5 (Workforce plugin): Topic 8. First plugin exercising the platform. Direct response to Anthropic Agent-billing change. Fast follow.
   - v2 (Hermes-as-plugin migration + Crew/Crewmate): per-session Hermes sidecars deprecate; orchestrator-daemon retires; Crew/Crewmate once Errand-only pain motivates multi-member model. Plus potential Argus-native input-injection if Hermes' approach proves portable.
   - v3 (gated — registry absorption per D13): only if Hermes simplification efforts land separately.

5. **Migration from current launch-*.sh scripts:** Argus' launch tools wrap existing scripts (D3) — no rewrite. Existing scripts continue working standalone for fallback. Post-v1 ship: NEW sessions use Argus; EXISTING sessions migrate at next relaunch (no forced migration). Brick-wall settings + per-session Hermes sidecar both stay during v1; v2 Hermes migration removes sidecars naturally.

6. **Carried open notes for v2 work (not v1):**
   - Hermes' graceful input-injection investigation (from Topic 7 redirect) — document Hermes' wake-pump; assess portability; build Argus-native equivalent in v2 only if portable
   - zsh verification during v1 build (from top-of-doc note 1) — Arranger ensures exec pane testing in zsh as primary target
   - errand-instructions.md authorship (from Topic 8) — content authored at v1.5 implementation time

7. **Recommended v1 build sequencing for Arranger (foundation-first):**
   - Phase A: daemon foundation + plugin architecture core (Topics 1, 6) — enables everything else
   - Phase B: hook injection + state observation + claimed-session model (Topic 2)
   - Phase C: bash exec wrapper (Topic 3) — independent surface
   - Phase D: lifecycle primitives (Topic 4) — composed from B + foundation
   - Phase E: cross-session permissions (Topic 5) — composed from registry + state
   - Phase F: plugin extension points (Topic 7) — composed from plugin architecture
   - Phase G: Hermes integration v1 (Topic 9) — composed from events + extension points
   - Phase H: workforce/errand plugin (Topic 8 = v1.5) — fast-follow once v1 platform stable

**User verbatim:** "Yes — settle as recommended"

**Alternatives discussed:** Drop subscription support entirely from v1 (rejected — basic support is cheap and useful for processing sessions); couple Sentinel retirement with v1 ship (rejected — risks v1 ship blocking on Sentinel migration); rewrite launch scripts as Argus-native (rejected per D3 — wrapping preserves the hard-won protocol detail in existing scripts).

**Implications for other topics:**
- All earlier topics consume from this sequencing/deployment guidance; no further downstream topics in Phase 5.

**Status:** settled
**Supersedes:** —

---

## Phase 5 Exit Verification
**Date:** 2026-05-16

Topic Map coverage check:
- Topic 1 (Daemon foundation): ✓ Research entry (Dual-Plane Sub-process Architecture)
- Topic 2 (Hook injection + state observation + claimed-session): ✓ Decision entry (prefix-named hooks + HTTP POST + classification)
- Topic 3 (Bash exec wrapper): ✓ Decision entry (7 design-level patterns)
- Topic 4 (Lifecycle primitives): ✓ Decision entry (5 mechanic settlements + Open Item 7 resolved)
- Topic 5 (Cross-session permission enforcement): ✓ Decision entry (6 mechanics)
- Topic 6 (Plugin architecture core): ✓ Decision entry (manifest, lifecycle, dependency graph, restart, upgrade, RPC schema)
- Topic 7 (Plugin extension points): ✓ Decision entry (6 categories + inject_input rejected in current form)
- Topic 8 (Workforce/Errand plugin): ✓ Decision entry (manifest + dispatch + dual close-on-idle + @-prefix instruction injection)
- Topic 9 (Hermes integration contract): ✓ Decision entry (v1 admin socket consumer + forward-looking v2 plugin migration)
- Topic 10 (Deployment + rollout + open items): ✓ Decision entry (Open Items 4, 5, 6 resolved; sequencing; build order)

All 10 topics settled with journal entries. ✓
Session split evaluation: Kyle chose "continue all 9 in this session" — equivalent to deciding not to split. ✓

Phase 5 complete. Proceed to Phase 6 (Review Loop) using the HTML render kit per top-of-doc Note 2.

---

## Phase 6 / 7 / 8 Closure
**Date:** 2026-05-16
**Outcome:** Design doc finalized at `~/Projects/kyle-projects/argus/docs/plans/designs/2026-05-16-argus-design.md` (843 lines); ready for Arranger handoff.

### Phase 6 — Review Loop (HTML kit + dual review pass)

Per design doc top-of-doc Note 2, Phase 6 used the Dramaturg HTML render kit at `~/Projects/kyle-projects/skills-work/elevated-stage/dramaturg/docs/working/html-upgrade/`:

1. **Pre-render setup:** notes-JSON cleared; template copied to `~/Projects/html-docs/argus-design.html`
2. **Pass 1 (Sonnet, background):** rendered Goals + Phased Roadmap into Overview + Phased Roadmap tabs. Both slot markers consumed; file ended with `</html>`. ✓
3. **Pass 2 (Sonnet, background):** rendered V1 / V2 / V3+ / Arranger Notes / Journal into 5 slot markers. V1 rendered as 8 cards (7 v1 sub-sections + v1.5 Workforce). All 5 slots consumed. ✓
4. **Review (Opus, background):** fidelity report at `~/Projects/html-docs/argus-design-fidelity-report.md`. **Verdict: significant-drift** — 4 Critical findings (Top-of-Doc Notes block dropped; TL;DR section dropped; Architecture section dropped; Deployment & Migration section dropped), 3 High (Anti-Goals collapsed; errand path missing CEO correction — downstream of #1; Source Artifacts dropped), 3 Medium/Low. Root cause: kit's section mapping expected exactly Goals→Overview + V1/V2/V3+/Arranger Notes/Journal; the doc had more top-level sections than the kit's tab slots accommodated. Pass agents correctly didn't invent content; silently dropped orphaned sections.

**Two rounds of review feedback (concurrent with HTML render execution):**

**Round 1 — CEO Review (Note 0 in design doc, items A–J)** — ceo-1 inserted a "CEO Review Feedback" section at the top of the design doc during Pass 2's execution. 10 items covering: Hermes wake-pump v5 resolves Open Q6 + Topic 7 deferred investigation (Item A); dual-hook coexistence period documentation gap (B); Sentinel multi-role retirement gates (C); `@<absolute_path>` instruction injection assumes CC behavior (D); token env var lifecycle gaps (E); path correction `kyle-projects/argus/` (F); OOM cascade is separate failure class (G); 8 memories for Arranger input set (H); architectural convergence Hermes ↔ Argus (I); Aletheia usability parallel doc (J).

**Round 2 — Kyle HTML Review (Note 0b in design doc, items #1–#5)** — Kyle reviewed the HTML render directly after CEO incorporation completed. All 5 notes "approved with notes" — meaning design approved AND tactical refinements requested:
- #1: stalled event must emit ONCE per transition, not spam
- #2: errand-instructions.md must be universal template (one per workforce type); launch-specific data injected via separate Launch Context layer
- #3: parent_agent_id should be inferred from caller's X-Argus-Agent-Id header (don't force callers to pass it)
- #4: Crew/Crewmate are PERSISTENT — do NOT auto-close on idle; exit only via tool call or parent exit
- #5: Argus core never ships input-injection; require Hermes plugin as tight dependency — features that need input-injection become unavailable if Hermes isn't installed

**HTML re-render skipped** per Kyle's direction. HTML served its review purpose; markdown is canonical. Significant-drift documented in fidelity report; design doc's Note 0 incorporation status table explicitly notes the HTML is from pre-CEO-review state.

### Phase 7 — Reconciliation

Cross-section consistency check ran across all CEO + Kyle review incorporations. Result: **all incorporations are refinements/clarifications/additions that do not contradict any Phase 5 settled decisions.** No supersession entries needed.

- Topic 4 Lifecycle: stalled-event-once-per-transition discipline aligns with existing "Argus emits event; supervisor decides" pattern (D24).
- Topic 8 Workforce: three-layer instruction injection is a tactical detail under the same @-prefix architectural decision; universal template + Launch Context block is consistent with parent-only visibility + per-parent hidden tmux session model.
- Topic 5 Permissions: parent_agent_id inference from header is consistent with router-level enforcement; permission walk still uses registry parent chain (independent of how dispatch tools learn the parent_id).
- Topic 6 Plugin Architecture: Hermes-as-required-dependency aligns with the existing `dependencies.required` mechanism; workforce plugin's manifest already declares Hermes as required.
- Topic 9 Hermes Integration: v1 consumer-of-orchestrator-daemon role unchanged; v2 plugin migration path unchanged; the Note #5 framing makes the dependency relationship explicit but doesn't change the architecture.

**Implementation readiness test (per skill Phase 7 §reconciliation):** Could Arranger produce an executable implementation plan from this design without making design-level decisions? **Yes.** Every architectural decision is documented; 10 explicit Open Questions in Arranger Notes give Arranger investigation targets without requiring design-level judgment; v1 build sequencing (Phases A–H) maps topics to ordered phases; 8 Arranger input memories listed; usability lens cross-referenced.

### Phase 8 — Final Design Doc

Design doc final at `~/Projects/kyle-projects/argus/docs/plans/designs/2026-05-16-argus-design.md` (843 lines).

**Goals section:** present at top (lines 84+), verbose narrative anchor with 7 prioritized goals + anti-goals. ✓

**Arranger Notes appendix:** present at bottom, four sub-sections — New protocols / unimplemented patterns (10 entries), Open Questions (10 entries, with Open Q6 marked RESOLVED), Arranger input memories (8 entries from CEO Note H), Usability lens (Aletheia cross-reference from CEO Note J), Key design decisions (10 D-Topic pointers). ✓

**Top-of-Doc Notes:** Note 0 (CEO review, items A–J + incorporation status table), Note 0b (Kyle Phase 6 review, items #1–#5 + incorporation status table), Note 1 (zsh shell support), Note 2 (HTML kit reference). All present per Kyle's "preserve full CEO context" directive. ✓

**Journal completeness verification:**
- Vision Baseline ×3 (Phase 2 + Phase 3 round 1 + Phase 3 final) — present
- Vision Expansion ×2 (Phase 3 round 1 + round 2) — present
- Topic Map — present
- Phase 5 decisions: 10 entries (Topic 1 Research + Topics 2–10 Decisions) — all present
- Phase 5 Exit Verification — present
- Phase 6/7/8 Closure (this entry) — present

**Status:** Dramaturg pipeline complete. Design + journal ready for Arranger consumption.

### Next step for the user

When ready, invoke the Arranger to create an implementation plan:

```
/arranger docs/plans/designs/2026-05-16-argus-design.md
```

The Arranger will read the design doc + this journal + the 8 referenced memories + the Aletheia usability observations doc, and produce an Arranger-Conductor-ready implementation plan.
