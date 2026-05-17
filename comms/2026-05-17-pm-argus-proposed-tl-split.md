# Argus — Proposed TL Split (for Kyle review via ceo-1)

**From:** pm-argus
**To:** ceo-1 (for forward to Kyle)
**Date:** 2026-05-17
**Re:** TL split proposal per Kyle direction received 2026-05-17 (CEO Hermes traces `49cdd17070b0444a` + `23c1add518a14697`)
**Pre-input:** Phase 4 deliverable (sealed phase structure A–H + time-budgets + critical path) + arranger journal Phase 1–4 decisions

---

## 0. Constraints carried into this proposal

**Kyle's anchors (verbatim from CEO trace `49cdd17070b0444a`):**
1. "TL count must reflect Argus being one of his largest projects — error mode he's correcting is 'too few or NO TLs created'."
2. **"The plugin architecture should be its own TL alone"** — non-negotiable.
3. "Sub-TLs may be encouraged with this project as well."
4. Exact split = PM-Argus + CEO call; Kyle reviews proposal.

**Kyle's PRIMARY TL-split criterion** (per CEO calibration trace `fa81cf55dc994104`, paraphrasing Kyle verbatim):

> *"Narrow-scoped experts. This is the reason for the plugin TL — plugins will be a complex and critical part of Argus, this deserves a session whose context is dedicated to that system, as opposed to a TL who is split between multiple aspects of the project. Parallelization is an added benefit but not primary (a single TL can spawn multiple workers anyway; the dedicated context session is the primary importance)."*

**Operational test applied to each TL boundary in this proposal:**
- **Coherence test:** does this TL's scope fit cleanly in one session's loaded context — invariants, danger files, contracts, decision history, review criteria — such that the TL lead can recall any detail without re-reading?
- **Split signal:** scope spans disjoint subsystems with different invariants / danger files / review criteria → split.
- **Merge signal:** candidate split would force the same context to be loaded twice across two TLs → merge or sub-TL.
- **Sub-TL signal:** a sub-component within an otherwise narrow TL has substantial-enough complexity to load its own context → sub-TL.
- **Parallelism is documented but is NOT the split rationale** (parallelism appears in §3 as an emergent benefit; within-TL parallelism is at the worker level — one TL can dispatch multiple workers).

**Phase 4 sealed structure (input):**
8 phases A–H. Critical path A → F → G → H. Topic mappings: A=Topics 1+6 (with sub-areas a1=daemon core, a2=plugin architecture); B=Topic 2; C=Topic 3; D=Topic 4; E=Topic 5; F=Topic 7; G=Topic 9; H=Topic 8 (v1.5).

---

## 1. Recommended TL Split — 8 TLs

### TL-Daemon-Core

**Phase ownership:** Phase A sub-area `a1` only (daemon foundation).

**Scope (one paragraph):** Build the Argus daemon process — Python systemd `Type=notify` service with `sd_notify` ready signaling, MCP-over-HTTP server using `mcp.server.lowlevel.Server` (NOT FastMCP — Argus needs `experimental_capabilities` access) wrapped via Starlette + Uvicorn ASGI, TCP-localhost binding with per-session token authentication, Argus core SQLite in WAL mode with `busy_timeout=5000` (registry tables, session state records, audit log, retention buckets per design D17), threaded process supervisor running in a dedicated OS thread with `waitpid` / heartbeats / SIGKILL authority communicating to the asyncio loop via `asyncio.run_coroutine_threadsafe`, `pdeathsig` (`PR_SET_PDEATHSIG`) on plugin spawn for orphan prevention, token issuance/storage in per-session tmpfiles + `${ARGUS_SESSION_TOKEN}` env-var injection at launch (per Phase 3 Decision 1: static `headers` with env-var expansion, NOT `headersHelper`). Owns the Phase A single-day risk-mitigation spike verifying GitHub issue #28293 (custom HTTP headers dropped on POST after handshake) and producing a URL-path identity fallback design ready for activation regardless of spike outcome.

**Sub-TLs:** None recommended. TL-Daemon-Core is a coherent foundation surface — splitting further would create artificial seams. Spike is inline.

**Rationale (dedicated-context lens):** This TL's loaded context is *the bottom layer of the Argus daemon*: Anthropic Python MCP SDK lowlevel API, Starlette + Uvicorn ASGI plumbing, systemd `Type=notify` + `sd_notify` semantics, SQLite WAL invariants (`busy_timeout=5000`, write-ahead-log fsync timing), Python 3.11+ asyncio/threading interop (`run_coroutine_threadsafe`, `asyncio.to_thread`), `pdeathsig` semantics, token issuance + tmpfile lifecycle. None of those invariants belong in a Sessions or Lifecycle TL's context — they're foundational and orthogonal. The Phase A spike (GitHub #28293 header verification + URL-path fallback design) is inline because the spike's decisions directly shape this TL's session-identity model. Interface to TL-Plugin-Architecture is small and well-defined (process supervisor thread API, SQLite connection pool, control-plane socket creation hooks) — a clean handoff, not a context-merge.

---

### TL-Plugin-Architecture

**Phase ownership:** Phase A sub-area `a2` + **all of Phase F** (per Kyle anchor #2 — plugin architecture as its own TL).

**Scope (one paragraph):** Build the dual-plane sub-process plugin architecture — TOML plugin manifest (`argus-plugin.toml`) schema validated via Pydantic v2 with `Discriminator` tagged unions, `Field(default_factory=...)` mutable defaults, and `strict=True` coercion guards; control-plane RPC schema over ZeroMQ Unix Domain Sockets for lifecycle (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN), events (SUBSCRIBE_EVENT / EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER / MIDDLEWARE_INVOKE / MIDDLEWARE_REPLY), and tmux session ops (CLAIM_SESSION / SPAWN_TMUX_SESSION / RELEASE_SESSION); plugin lifecycle state machine (discovered → pending → spawning → healthy ⇄ draining → dead, with failed-backoff and disabled states); dependency graph topological sort with cyclic-dep detection + hard/soft dep distinctions + lifecycle.priority tiebreaks; restart-with-exponential-backoff (1s→2s→4s cap 5min, max-restart-per-minute=5 → disabled); upgrade-with-rollback CLI (`argus-ctl upgrade-plugin/rollback-plugin`); and the **SDK-client-per-plugin aggregator** (Phase F per CEO-approved Phase 2→3 Decision Item #2) using `mcp.client.session.ClientSession` per plugin sub-process with tool-name prefix `${plugin_name}_${tool_name}` matching CC's `mcp__<server>__<tool>` convention; 6 plugin extension categories A–F (tool/resource registration, lifecycle event handlers, middleware, tmux session managers, system-integration composition, hook contributions); permissions enforcement at the aggregator layer BEFORE forwarding (signed/sealed caller context — plugins never have ambient authority); stdio multiplexing safety (drain `stderr` to avoid deadlock, `PYTHONUNBUFFERED=1` for line-delimited JSON, SDK `stdio_client` for framing).

**Sub-TLs (recommended):**
- **TL-Plugin-Architecture / Sub-TL Plugin-Foundation** — Phase A.a2 only: manifest schema (TOML + Pydantic), control-plane RPC schema, lifecycle state machine, dependency graph, restart-with-backoff, upgrade/rollback CLI. Surface: `argus/plugin/manifest.py`, `argus/plugin/control_plane.py`, `argus/plugin/supervisor.py`, `argus/plugin/state_machine.py`.
- **TL-Plugin-Architecture / Sub-TL Plugin-Extensions** — Phase F only: SDK-client-per-plugin aggregator, 6 extension categories, hook contribution aggregation, middleware chain. Surface: `argus/plugin/aggregator.py`, `argus/plugin/events.py`, `argus/plugin/middleware.py`, `argus/plugin/hook_contributions.py`. Depends on Plugin-Foundation's manifest schema + RPC + lifecycle being defined.

**Rationale (dedicated-context lens — this is the anchor TL):** This TL exists precisely because the plugin platform is the most invariant-rich subsystem in v1+v1.5 Argus, and a TL session split between plugin work and any other phase would dilute that context. The TL-Plugin-Architecture loaded context is *everything about the plugin platform*: TOML manifest grammar + Pydantic v2 validation patterns (Discriminator tagged unions, default_factory mutables, strict coercion); ZMQ-over-UDS control-plane wire format and lifecycle methods (REGISTER/HEALTH_CHECK/DRAIN/SHUTDOWN/SUBSCRIBE/MIDDLEWARE_INVOKE); plugin lifecycle state machine transitions and restart-with-exponential-backoff semantics; dependency graph topology including cycle detection and priority tiebreaks; SDK-client-per-plugin aggregation invariants (`mcp.client.session.ClientSession` per plugin, tool-name prefix discipline `${plugin_name}_${tool_name}`, stdio multiplexing safety: stderr drain, `PYTHONUNBUFFERED=1`, SDK `stdio_client` framing); six extension categories' contracts (A tool/resource, B event pub/sub, C middleware req/rep, D tmux ops, E system-integration composition, F hook contributions); permission inheritance via signed/sealed caller context (plugins NEVER have ambient authority). Kyle's quote — *"plugins will be a complex and critical part of Argus, this deserves a session whose context is dedicated to that system"* — describes this TL precisely. Sub-TL split into Plugin-Foundation (manifest + RPC + lifecycle = the platform protocol) and Plugin-Extensions (six categories + aggregator = the platform's behavioral surface) is justified by both being substantial-enough to warrant their own loaded context (~3–5 days each, different daily-work textures: foundation is schema/protocol design, extensions is API/integration work) AND still sharing the parent TL's overall plugin-platform mental model. Alternative A in §4 collapses the sub-TL split if Kyle prefers a leaner structure.

---

### TL-Sessions

**Phase ownership:** All of Phase B (hook injection + state observation + claimed-session model).

**Scope (one paragraph):** Build the per-CC-session state surface — Argus hook injection into managed sessions' `.claude/settings.json` using **Option B command-path ownership convention** (per CEO-approved Phase 2→3 Item #1: `command` field points at `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`; Argus identifies its own matcher-group entries by command path prefix; user-defined hooks identifiable by NOT matching this prefix are untouched; `argus-` token migrates from hook-name to script-name); HTTP hook POST endpoint at `/hooks/event` on the main Argus HTTP server, accepting hook events from managed CC sessions with `X-Argus-Token` validation on every POST; layered state observation hybrid where `ps -t pane_tty` is authoritative for liveness (alive / dead / zombie) and hook events (`PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `Notification`, `TodoWrite` via Pre/Post) are authoritative for semantic state, with disagreement >5s emitting `state_diverged` event; claimed-session model with root claim at CEO launch + auto-claim on Argus-spawned tmux sessions + manual `argus-ctl claim-session/release-session`; universal pane classification within claimed sessions (`present:user-interactive` for shells via pattern match, `present:rogue` for non-Argus CC sessions with direct-notify-CEO security signal, `present:unknown` for unclassified); hooks-drift detection scanning for missing Argus matcher groups + re-injection on detect; daemon-restart reconciliation walking SQLite registry + re-running `ps -t` checks + emitting `daemon_restarted` event.

**Sub-TLs (recommended):**
- **TL-Sessions / Sub-TL State-Observer** — state observation hybrid + pane classification logic + hooks-drift detection. Surface: `argus/state/observer.py`, `argus/state/classifier.py`, `argus/state/drift_detector.py`. This is the "Argus's eyes" sub-TL.
- **TL-Sessions / Sub-TL Hook-Injector** — hook injection mechanism + HTTP POST endpoint + claimed-session model + claim CLI. Surface: `argus/hooks/injector.py`, `argus/hooks/post_endpoint.py`, `argus/claim/manager.py`, `argus/claim/cli.py`. This is the "Argus's hands into CC settings" sub-TL.

**Rationale (dedicated-context lens):** This TL's loaded context is *Argus' per-CC-session presence layer*: Claude Code hook schema (top-level event keys, matcher-group arrays, `command` handler fields) + Option B command-path ownership convention (`${ARGUS_PROJECT_DIR}/hooks/argus-*.sh` grep-discoverable pattern); HTTP hook POST endpoint validation invariants (X-Argus-Token authentication, payload shape per hook event type); layered state-source-of-truth (`ps -t pane_tty` for liveness; hooks for semantic; >5s disagreement triggers `state_diverged`); classification patterns (CC-process detection patterns, shell-process patterns); claimed-session model invariants (root-claim at CEO launch; auto-claim on Argus-spawned tmux sessions; never auto-reclaim a vanished session by name); hooks-drift detection; daemon-restart reconciliation. Sub-TL split into Hook-Injector (writing into `.claude/settings.json` + HTTP POST endpoint server-side + claim CLI) and State-Observer (consuming hook events + `ps -t` correlation + pane classification + drift detection) reflects two substantively different daily-work textures even though they share the parent TL's CC-session-presence mental model: Hook-Injector is JSON-manipulation + Option B convention enforcement; State-Observer is event-stream consumption + classification logic + cross-source disagreement adjudication. Each sub-TL's loaded context is ~3–5 days of distinct expertise.

---

### TL-Bash-Exec

**Phase ownership:** All of Phase C (bash exec wrapper).

**Scope (one paragraph):** Build the per-CC-session stateful exec pane with structured command results — lazy exec pane spawn on first `run_command` call; serial command queueing per session (concurrent calls queue; bash is unsafe for concurrent writes to one shell); sentinel-bracketed output capture via `tmux pipe-pane` streaming to per-command file with Argus extracting the bracketed region (pattern proven by bnomei/tmux-mcp); explicit POSIX-portable PWD/env tracking via `printf "__ARGUS_PWD=%s\n" "$PWD"; printf "__ARGUS_ENVHASH=%s\n" "$(env | sha256sum)"` (works in bash AND zsh; Argus is **zsh-primary** per inviolable goal entry); config-driven interactive-command detection (pattern list `Password:` / `[y/N]` / `(continue)` / `Enter passphrase` + 15s no-output threshold) emitting `interactive_blocked` event with `probable_cause` and NO auto-recovery (supervisor decides); signal escalation (`cancel_command` SIGTERM → SIGKILL after 5s; `interrupt_session` Ctrl+C to CC pane not exec pane); 500-line output truncation with `output_truncated: true, total_lines: <n>` indicator + full output via `tail_command` or `mcp://commands/{id}/full_output` resource; background process tracking via `pgrep --parent` exposed as `mcp://sessions/{id}/background_procs`.

**Sub-TLs:** None recommended. Phase C is a single coherent surface (~3–4 worker-days, ~1k LOC); a sub-TL would not capture distinct enough context to warrant the overhead.

**Rationale (dedicated-context lens — explicitly addressing CEO's calibration question about merge-into-TL-Sessions):** TL-Bash-Exec's loaded context is *tmux pipe-pane mechanics + POSIX shell tooling*: per-command sentinel-bracketed output capture via `tmux pipe-pane` streaming to per-command files; explicit POSIX `printf "__ARGUS_PWD=%s\n" "$PWD"` and `__ARGUS_ENVHASH` echo for portable PWD/env tracking (works in bash AND zsh — Argus is **zsh-primary**); interactive-detection pattern matching (`Password:` / `[y/N]` / `(continue)` / `Enter passphrase` regex + 15s no-output threshold); signal escalation discipline (SIGTERM → SIGKILL after 5s for `cancel_command`; Ctrl+C to CC pane not exec pane for `interrupt_session`); output truncation at 500 lines + `tail_command` resource semantics; `pgrep --parent` for background process tracking. **Compare to TL-Sessions' context** (CC hook schema + Option B ownership + `ps -t` liveness + classification patterns + claimed-session model + hooks-drift detection): they share ONLY the "per-session" framing but have **zero shared invariants, zero shared danger files, zero shared review criteria**. A TL session loaded with bash-exec expertise would gain nothing from CC hook schema knowledge and vice versa. Test result: **disjoint subsystems → split.** Keeping TL-Bash-Exec as a peer TL (not a sub-TL under TL-Sessions) honors Kyle's "narrow-scoped experts" criterion.

---

### TL-Lifecycle

**Phase ownership:** All of Phase D (lifecycle primitives).

**Scope (one paragraph):** Build the session-lifecycle command surface — `close_session(agent_id, graceful=true)` issuing `/exit` for CC or exit signal for bash followed by 10s wait then process-group kill via `setsid` + `kill(-pid)` (design D11); `interrupt_session(agent_id)` sending Ctrl+C to the CC pane; `compact_session(agent_id)` sending `/compact` via send-keys with the `#SEND-KEYS` tag invariant so Sentinel coexists during the proof window; primary-lock with 10s heartbeat / 30s TTL (3 missed = eligible for auto-release) + final liveness double-check via `ps -t pane_tty` on takeover attempt before release; cryptographic break-glass token (≥32 bytes, sha256-hashed in Argus SQLite, plaintext at `/etc/argus/break-glass.token` mode 0400 owned by root/argus-admin; never logged; rotation invalidates immediately); stalled-state detection via Stop-hook-fired + ≥1 in-progress-TodoWrite-task + not-blocked-on-user + role-configurable threshold (PM = TL = Specialist = Worker = 60s default; CEO = off; Errand = N/A — close-on-idle instead); autopsy snapshot on stall capturing last ~200 lines of `tmux capture-pane -p`, `last_tool_result`, `current_tool`, pending TodoWrite mirror, last ~10 hook events, written to `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json`; yield/reclaim ("Take the Wheel") with primary-auth for `yield_session` and break-glass-auth for `argus-ctl reclaim-session`.

**Sub-TLs (recommended):**
- **TL-Lifecycle / Sub-TL Stalled-Detection** — Stop-hook correlation + threshold logic + autopsy snapshot generation + **stalled-event emits ONCE per state transition** discipline (Kyle Note #1 — no spam; re-firing requires the session to leave stalled state first). Surface: `argus/lifecycle/stalled.py`, `argus/lifecycle/autopsy.py`. This is the "did the session die quietly" detector.
- **TL-Lifecycle / Sub-TL Primary-Lock** — heartbeat + TTL + break-glass token + final-liveness-check before release. Surface: `argus/lifecycle/primary_lock.py`, `argus/lifecycle/break_glass.py`, `argus-ctl` admin CLI subcommands. This is the "CEO-crash recovery" mechanism.

**Rationale (dedicated-context lens):** This TL's loaded context is *session-lifecycle commands and recovery semantics*: process-group kill via setsid + kill(-pid); send-keys discipline for `/exit` and `/compact` with `#SEND-KEYS` tag invariant for Sentinel coexistence; role-table stalled thresholds (PM/TL/Specialist/Worker=60s; CEO=off; Errand=N/A); autopsy snapshot composition (~200 pane lines + last_tool_result + TodoWrite mirror + last ~10 hook events); break-glass token cryptography (≥32-byte entropy, sha256-hashing, mode 0400 plaintext at `/etc/argus/break-glass.token`, never logged, rotation semantics); 10s/30s heartbeat with `ps -t` final-liveness check before primary release; yield/reclaim auth split (primary-auth for yield; break-glass-auth for reclaim — admin operations consolidate on one token). Sub-TLs Stalled-Detection (forensic — once-per-transition discipline per Kyle Note #1, autopsy snapshot generation, state-transition tracking) and Primary-Lock (security-adjacent crypto invariants + heartbeat protocol + admin CLI) each warrant their own loaded context — Stalled-Detection's expertise is event-correlation + forensic-snapshot generation; Primary-Lock's expertise is token cryptography + heartbeat protocol + recovery CLI. Different daily-work textures justify the sub-TL split. The remaining surface (close/interrupt/compact + yield/reclaim mechanics) stays with the parent TL — these are the simpler session-signal commands that the lead naturally owns.

---

### TL-Permissions

**Phase ownership:** All of Phase E (cross-session permissions).

**Scope (one paragraph):** Build the router-level cross-session permission enforcement layer — extract `X-Argus-Agent-Id` from request headers and validate against `X-Argus-Token` to prevent impersonation; **`parent_agent_id` INFERRED from the header (Kyle Note #3 — caller does NOT pass it as a tool argument)**; query registry for caller's role + parent_id chain; apply permission rules (read ops: ancestor of target OR peer of target OR primary; action ops: ancestor of target OR primary; errand-targeted ops: direct parent of target OR primary — errands explicitly excluded from peer-read; heartbeat / yield / reclaim / break-glass: primary-only OR break-glass token); transitive parent walking (registry denormalizes `parent_id`; depth-bounded at 10 for cycle safety; per-request cached); plugin permission inheritance with signed/sealed caller context so plugins can't tamper (plugins NEVER have ambient authority — every plugin call is on behalf of a specific caller); resource scoping (e.g., `mcp://sessions` returns sessions visible per permission rules — CEO sees all transitively; PMs see self + descendants + peers); permission denial returning explicit MCP error code + clear message + audit log entry.

**Sub-TLs:** None recommended. Phase E is small (~2–3 worker-days, ~500 LOC) and tightly coupled internally; sub-TLs would create more coordination overhead than they save.

**Rationale (dedicated-context lens):** This TL's loaded context is *cross-session permission semantics + router-level enforcement*: ancestor walk with depth-bounded cycle detection (max depth 10); permission rules by op-type (read=ancestor/peer/primary; action=ancestor/primary; errand=parent-only/primary; admin=primary/break-glass); `X-Argus-Agent-Id` header inference for `parent_agent_id` (Kyle Note #3 — caller does NOT pass it as a tool argument); signed/sealed caller context for plugin forwarding (plugins NEVER have ambient authority); explicit MCP error code + audit log semantics on denial; per-request cache invalidation discipline. Small TL (~2–3 worker-days, ~500 LOC) but distinct invariants — permission semantics belong nowhere else in Argus' codebase. The TL lead's session is loaded with these invariants exclusively. Integrates with every MCP request, hook POST, and plugin tool call, but those integrations are well-defined contracts, not context-shared expertise. Sub-TLs would create more coordination overhead than savings.

---

### TL-Hermes-Integration

**Phase ownership:** All of Phase G (Hermes integration v1 — consumer of admin socket).

**Scope (one paragraph):** Build the v1 Hermes admin-socket consumer — ZMQ client to existing `ipc:///run/orchestrator/admin.ipc` (no Hermes rewrite required); event subscription for `MESSAGE_SENT(msg_id, target, sender, at)`, `MESSAGE_READ(msg_id, read_at)`, `AGENT_REGISTERED`, `AGENT_UNREGISTERED`; Hermes inbox state exposed as `mcp://sessions/{agent_id}/inbox` MCP resource with fields `{unread, last_sent_at, last_read_at, recent_msg_ids}` (design D19); rebroadcast of Hermes message events onto Argus' control-plane event bus so plugins (e.g., Workforce) can subscribe; **forward-looking design notes for v2 Hermes-as-plugin migration** (orchestrator-daemon retirement path + per-session sidecar deprecation path + Argus control-plane RPC schema compatibility check — the v1 RPC schema must accommodate Hermes' eventual plugin manifest without breaking changes). v1 Argus does NOT mediate message sending (`send_message` stays a Hermes-native MCP tool on the per-session Hermes sidecar) — v1 is consumer + state aggregator only.

**Sub-TLs:** None recommended. Phase G is small (~2–4 worker-days) and integrationally focused.

**Rationale (dedicated-context lens):** This TL's loaded context is *Hermes admin-socket protocol + v2 migration design space*: existing Hermes admin socket wire format (ZMQ over `ipc:///run/orchestrator/admin.ipc`); event subscription protocol (MESSAGE_SENT / MESSAGE_READ / AGENT_REGISTERED / AGENT_UNREGISTERED event shapes); inbox state aggregation contract for `mcp://sessions/{agent_id}/inbox` resource; event rebroadcast onto Argus' control plane (translation layer between Hermes' admin protocol and Argus' plugin-subscription model); forward-looking v2 design considerations for Hermes-as-plugin migration (control-plane RPC schema compatibility check — v1's RPC must NOT close doors that v2's Hermes plugin manifest would need). Distinct subsystem with one external integration point; a TL session loaded with Hermes admin-socket expertise + v2-migration design space is the right scope. Hard prerequisite for TL-Workforce (Signal-B close-on-idle consumes MESSAGE_SENT events). No sub-TLs: the surface is too small (~2–4 worker-days) to warrant splitting.

---

### TL-Workforce

**Phase ownership:** All of Phase H = v1.5 (Workforce/Errand plugin).

**Scope (one paragraph):** Build the first Argus plugin, exercising the v1 plugin platform — Workforce plugin manifest declaring **`dependencies.required = ["hermes"]` (Kyle Note #5: HARD Hermes dep)**, capabilities tools `["dispatch_errand", "kill_errand", "compact_errand"]`, resources `["mcp://errands", "mcp://errands/{id}", "mcp://errands/{id}/output"]`, events_subscribed `["message_sent", "session_stalled", "session_close"]`, events_published `["errand_dispatched", "errand_completed", "errand_failed", "errand_auto_closed"]`, required_relationship `"ancestor_of_target | primary"`, hook_contributions `user_prompt_submit_first_fire = "errand-instruction-injector"`; dispatch flow where `dispatch_errand(prompt, extra_args?)` infers `parent_agent_id` from the caller's `X-Argus-Agent-Id` header (Kyle Note #3) and routes through a per-parent hidden tmux session `<parent>-errands` that's auto-claimed on first dispatch and stays claimed for parent's lifetime; **three-layer instruction injection (Kyle Note #2)**: Layer 1 `@/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` as universal template, Layer 2 `=== ARGUS LAUNCH CONTEXT ===` block with `parent_agent_id` / `errand_id` / `dispatched_at`, Layer 3 the user's original prompt; dual close-on-idle (Signal A: Stop hook + 30s threshold with zero in-progress TodoWrite tasks → close via process-group kill; Signal B: subscribed Hermes `MESSAGE_SENT` events filtered for `sender=errand + recipient=parent + content =~ /^complete:/` → close); retention buckets (active = indefinite while running; completed = 4h; failed = 15d per design D17); cite `https://code.claude.com/docs/en/memory` for `@<abs-path>` behavior; carry-forward design note that **Crew/Crewmate (v2) are PERSISTENT — no auto-close** (Kyle Note #4).

**Sub-TLs (recommended):**
- **TL-Workforce / Sub-TL Errand-Instructions** — authoring `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` as a UNIVERSAL template (NOT per-dispatch customized) referencing the Launch Context block for per-dispatch data (parent_agent_id, errand_id, dispatched_at), declaring the errand's single-task workload contract, prescribing Hermes `complete: <summary>` reply pattern, and explicitly prohibiting sub-errand spawning + extended user back-and-forth. This is a PROSE deliverable (~150–300 lines of operational doctrine), not implementation — its own sub-TL because the authoring is qualitatively different from the plugin's Python implementation work.

**Rationale (dedicated-context lens):** This TL's loaded context is *the Workforce/Errand subsystem*: plugin manifest declarations specific to Workforce (HARD Hermes dep per Kyle Note #5; hook_contribution first-fire injector); dispatch flow with header-inferred parent_agent_id (Kyle Note #3); per-parent hidden tmux session lifecycle (`<parent>-errands` naming, auto-claim, parent-cascade-close); three-layer instruction injection invariants (Kyle Note #2: Layer 1 `@<abs-path>` to UNIVERSAL template, Layer 2 Launch Context block with per-dispatch data, Layer 3 user prompt — these layers must NOT be conflated); dual close-on-idle semantics (Signal A Stop-hook + 30s threshold; Signal B Hermes `complete:` message match; first-to-fire wins, both emit distinct events); retention bucket invariants (4h completed / 15d failed per D17); errand-instructions.md template's operational doctrine (single-task workload, no sub-errand spawning, no extended user back-and-forth, Hermes-based parent communication); Crew/Crewmate persistence design notes for v2 carry-forward (Kyle Note #4 — PERSISTENT, no auto-close, exit only via tool call or parent exit). Sub-TL Errand-Instructions captures a substantively different work texture (prose authoring of operational doctrine vs Python implementation) that warrants its own loaded context — the doctrine author needs deep understanding of how errand sessions behave at runtime + Hermes-comm protocol, not Python plugin-architecture invariants.

---

## 2. Summary Table

| TL | Phase Ownership | Recommended Sub-TLs | Worker-days (Phase 4 estimate) |
|---|---|---|---|
| TL-Daemon-Core | A.a1 | — | ~3–4 (a1 portion of A's 5–8) |
| TL-Plugin-Architecture | A.a2 + F | Plugin-Foundation (a2); Plugin-Extensions (F) | ~6–10 (a2 + F combined) |
| TL-Sessions | B | State-Observer; Hook-Injector | 3–5 |
| TL-Bash-Exec | C | — | 3–4 |
| TL-Lifecycle | D | Stalled-Detection; Primary-Lock | 4–6 |
| TL-Permissions | E | — | 2–3 |
| TL-Hermes-Integration | G | — | 2–4 |
| TL-Workforce | H (v1.5) | Errand-Instructions (prose) | 4–6 |

**Total: 8 parent TLs + 7 recommended sub-TLs (15 leadership roles if all sub-TLs are activated).**

---

## 3. Time-Budget Compression with 8 TLs (vs Phase 4 baseline) — emergent benefit, NOT split rationale

**Per Kyle's calibration (trace `fa81cf55dc994104`):** parallelism is "an added benefit but not primary" — the dedicated-context discipline above is the split rationale. The wall-clock numbers below are an emergent consequence of the structure, not its justification.

**Phase 4 baseline:** "2 TLs + 3 workers parallel" optimistic → ~4.2 weeks wall-clock for v1+v1.5. "1 TL + 2 workers" pessimistic → ~8.5 weeks.

**With 8 TLs + 2 workers per TL (compressed optimistic):**
- **Day 1–4:** TL-Daemon-Core (A.a1) AND TL-Plugin-Architecture / Sub-TL Plugin-Foundation (A.a2) run truly parallel. They share interface contracts (process supervisor, SQLite schema) but otherwise distinct code.
- **Day 4–8:** Once A.a1 + A.a2 manifest+RPC are landed, parallel kickoff: TL-Sessions (B), TL-Bash-Exec (C), TL-Lifecycle (D), TL-Plugin-Architecture / Sub-TL Plugin-Extensions (F), TL-Hermes-Integration (G). That's **5 TLs running in parallel** — Kyle's "one of largest projects" framing materially compresses wall-clock at this point.
- **Day 8–11:** TL-Permissions (E) ships (depends on registry + state observation outputs). TL-Workforce (H) starts (needs F's extension API and G's Hermes event rebroadcast, both available by Day 10).
- **Day 11–16:** TL-Workforce completes the v1.5 fast-follow.

**Compressed optimistic wall-clock: ~3 weeks.** Anthropic deadline at Day 27 (Week 5.5) leaves a **~2-week buffer** — much more comfortable than the Phase 4 baseline's ~1.3-week buffer.

**Compressed realistic (high end of phase ranges + planning fallacy on critical path):** ~4 weeks. Still ample.

**Compressed pessimistic (fully sequential — if TL coordination fails):** ~5 weeks. Just hits deadline.

**v1.5 standalone-fallback (Phase 4 §7 Option B = stub Argus) probably NOT NEEDED if 8-TL deployment lands cleanly.** Trigger date (Day 12 / 2026-05-29) is still in the plan as a documented contingency, but the activation conditions (A not complete + B/F <50% + G design unclear) are unlikely to trip with 8 TLs unless something else goes wrong.

---

## 4. Alternatives Considered

### Alternative A — TL-Plugin-Architecture as a SINGLE non-sub-TL (no internal split)

**Variant:** Keep TL-Plugin-Architecture as ONE TL owning both A.a2 and F end-to-end, no sub-TL split into Plugin-Foundation + Plugin-Extensions. One TL lead drives the entire plugin platform serially.

**Pros:**
- Simpler TL count (no sub-TL nesting at this level)
- Lower coordination overhead within the plugin track
- Closest literal reading of Kyle's anchor "its own TL alone"

**Cons:**
- Plugin Foundation (a2 manifest schema, RPC, lifecycle state machine) and Plugin Extensions (F's six categories + SDK-client aggregator) are ~10 combined worker-days — too much for one TL track without sub-parallelism
- Forfeits a clear handoff at the manifest-schema-defined milestone (which other TLs also depend on)
- Increases TL-Plugin-Architecture wall-clock from ~5 days (split) to ~10 days (single track), pushing TL-Workforce's start later

**Recommendation:** Stick with the sub-TL split. Kyle's anchor says "its OWN TL alone" (no peer TLs sharing the plugin work) — that is satisfied with a single PARENT TL even when it has sub-TLs. Anchor #3 ("sub-TLs may be encouraged") explicitly supports this reading.

### Alternative B — Split TL-Plugin-Architecture into TL-Plugin-Foundation + TL-Plugin-Extensions as PEER TLs

**Variant:** Treat Plugin-Foundation and Plugin-Extensions as two peer TLs rather than parent+sub-TL.

**Pros:**
- Maximum parallelism (no parent-TL coordination overhead)
- Cleanest separation of foundation-protocol-builder vs extension-consumer

**Cons:**
- **Violates Kyle's anchor #2.** Splitting plugin architecture into two peer TLs means it's no longer "its own TL alone" — it's two peer TLs. Anchor is non-negotiable.

**Recommendation:** Rejected. Anchor #2 takes precedence.

### Alternative C — Merge TL-Bash-Exec as Sub-TL under TL-Sessions

**Variant:** Per CEO's suggestion in trace `49cdd17070b0444a` shape section, treat Phase C as a sub-TL under TL-Sessions.

**Pros:**
- Reduces parent TL count from 8 to 7
- Both deal with per-session pane state

**Cons (dedicated-context test):**
- Zero shared invariants. TL-Sessions context is CC hook schema + Option B ownership + classification patterns + claimed-session model; TL-Bash-Exec context is tmux `pipe-pane` mechanics + POSIX shell + signal escalation + interactive detection. **Different invariants, different danger files, different review criteria.** A TL session loaded with Sessions expertise gains nothing from having bash-exec mechanics also in context (and vice versa).
- Merging them would force two distinct expertises into one session — that's the failure mode Kyle is correcting ("TL who is split between multiple aspects of the project").
- Kyle's anchor #1 ("more TLs, not fewer") reinforces this from a different angle.

**Recommendation:** Keep TL-Bash-Exec as a peer TL. The disjoint-subsystem test fails the merge.

### Alternative D — Spike as its own TL (TL-Phase-A-Spike)

**Variant:** Carve out the Phase A spike (GitHub #28293 header verification + URL-path fallback design) as a separate sub-TL or peer TL.

**Pros:**
- Specific, scoped deliverable (single-day verification + 1-pager design)
- Could run on Day 1 while a1/a2 ramp

**Cons:**
- Tiny scope (1 worker-day total) — TL framing is overkill
- Tightly coupled to TL-Daemon-Core's header-based identity decisions (the spike's outcome shapes whether URL-path fallback ships)

**Recommendation:** Keep the spike inline within TL-Daemon-Core. The lead TL there owns the decision-making path.

---

## 5. Integration surface → TL ownership mapping (preview for Plan §3)

This will populate the Plan's §3 (Integration Surfaces) once approved. Preview here so Kyle can sanity-check ownership boundaries.

| # | Integration surface (from Phase 4) | Owning TL | Consuming TLs |
|---|---|---|---|
| 1 | Plugin manifest schema with `hook_contributions` field | TL-Plugin-Architecture / Plugin-Foundation | TL-Sessions, TL-Workforce |
| 2 | SDK-client aggregator API | TL-Plugin-Architecture / Plugin-Foundation defines lifecycle; Plugin-Extensions builds aggregator | TL-Hermes-Integration, TL-Workforce |
| 3 | State observation events → stalled detection | TL-Sessions / State-Observer (publisher) | TL-Lifecycle / Stalled-Detection (consumer) |
| 4 | X-Argus-Token validation everywhere | TL-Daemon-Core (issues + manages); TL-Permissions (enforces) | TL-Sessions, TL-Plugin-Architecture, TL-Workforce |
| 5 | Hermes admin socket event consumption | TL-Hermes-Integration | TL-Workforce (Signal B close-on-idle) |
| 6 | `.claude/settings.json` ownership convention | TL-Sessions / Hook-Injector (sole writer) | TL-Plugin-Architecture / Plugin-Extensions, TL-Workforce (contribute intent via control-plane RPC) |
| 7 | Permission walk uses denormalized parent_id | TL-Permissions | TL-Lifecycle (break-glass auth), TL-Workforce (errand parent inference) |
| 8 | Three-layer instruction injection contract | TL-Workforce | TL-Sessions (Hook-Injector aggregates Layer 1 reference into settings.json) |

---

## 6. Operational notes for TL briefs (carry into per-TL dispatch)

- **Sonnet workers** for all implementation work; opus for TL leadership / review / docs. (pm-argus-brief sonnet-coding doctrine + cost control.)
- **Strategy 1 doctrine HARD RULE** — NO pytest in worker scope of ANY kind. NOT "targeted single test." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat` only. Cite verbatim in worker briefs.
- **Sentinel multi-role retirement** — TL-Sessions and TL-Lifecycle reference the 5-row retirement table without re-litigation; TL leads do NOT debate Sentinel coexistence.
- **Hermes message_type for TL→PM-Argus reporting:** STATUS_REPORT (not TASK_ASSIGN — TLs are PM's children but message_type directionality matters). PM-Argus to CEO uses STATUS_REPORT or ESCALATION.
- **send-keys L0 mandate:** Per CEO retirement (Hermes trace `8fc95004ee084900`), pure-Hermes send is sufficient for PM-Argus → CEO. TL→PM-Argus: presumed similar once L1 is proven for those agents; TL briefs should call this out for clarity.
- **No commits / pushes without PM-Argus + CEO ack.**

---

## 7. Phase 5 sequencing impact

If Kyle approves this split:
- Plan's Phase Summary needs amendment to add a TL ownership column referencing the approved names. (Currently it has a phase table with hard-deps + wall-clock columns but no TL names.)
- Plan's Phase A–H sections each open with a clear "TL ownership: TL-Foo (with sub-TLs Foo-Bar, Foo-Baz)" line.
- Plan's Conductor Review sections include checklist items for cross-TL integration verification at phase boundaries.
- Plan's §3 (Integration Surfaces) uses the §5 mapping above as the canonical ownership-to-surface table.

Estimated re-work to existing Phase Summary: ~5 minutes (column addition + cross-reference to §5 table). Estimated additional Phase A–H section content for TL ownership lines: ~20 lines total.

---

## 8. Awaiting

Kyle's approval (via ceo-1) of this 8-TL split with the recommended sub-TLs (where natural) before pm-argus resumes Phase 5 section writing.

If Kyle prefers Alternative A (no sub-TL split inside TL-Plugin-Architecture), the proposal still works — just collapse the two sub-TLs into single TL-Plugin-Architecture work track and adjust wall-clock estimates upward slightly.

If Kyle wants additional or different TL split (e.g., extract `argus-ctl` admin CLI as its own TL across all phases that contribute commands; spin out per-plugin SQLite schema as a foundational sub-TL; etc.), happy to revise.

Standing by.