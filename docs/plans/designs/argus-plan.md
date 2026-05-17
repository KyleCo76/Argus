---
title: "Argus Implementation Plan"
date: 2026-05-17
type: implementation-plan
feature: "Argus"
design-doc: "docs/plans/designs/2026-05-16-argus-design.md"
tier: 2
---

# Implementation Plan: Argus

<!-- plan-index:start -->
<!-- verified:2026-05-17T14:12:38 -->
<!-- overview lines:55-88 -->
<!-- phase-summary lines:90-140 -->
<!-- phase:A lines:142-199 title:"Daemon Foundation + Plugin Architecture Core" -->
<!-- conductor-review:A lines:201-236 -->
<!-- phase:B lines:238-299 title:"Hook Injection + State Observation + Claimed-Session Model" -->
<!-- conductor-review:B lines:301-338 -->
<!-- phase:C lines:340-395 title:"Bash Exec Wrapper" -->
<!-- conductor-review:C lines:397-433 -->
<!-- phase:D lines:435-496 title:"Lifecycle Primitives" -->
<!-- conductor-review:D lines:498-537 -->
<!-- phase:E lines:539-604 title:"Cross-Session Permissions" -->
<!-- conductor-review:E lines:606-643 -->
<!-- phase:F lines:645-716 title:"Plugin Extension Points" -->
<!-- conductor-review:F lines:718-753 -->
<!-- phase:G lines:755-817 title:"Hermes Integration v1 (Consumer)" -->
<!-- conductor-review:G lines:819-856 -->
<!-- phase:H lines:858-939 title:"Workforce / Errand Plugin (v1.5)" -->
<!-- conductor-review:H lines:941-981 -->
<!-- plan-index:end -->

<sections>
- overview
- phase-summary
- phase-A
- conductor-review-A
- phase-B
- conductor-review-B
- phase-C
- conductor-review-C
- phase-D
- conductor-review-D
- phase-E
- conductor-review-E
- phase-F
- conductor-review-F
- phase-G
- conductor-review-G
- phase-H
- conductor-review-H
</sections>

<!-- overview -->
<section id="overview">
## Overview

<core>
**Argus is a tmux + Claude Code session orchestrator** — a systemd-managed Python daemon plus a first-class plugin platform that gives the CEO/PM/TL orchestration system structured determinism over its cross-session work. Today the orchestration layer behaves like a sysadmin: it greps ANSI-polluted scrollback, remembers session lists by hand, babysits launch scripts when focus is stolen or input gets stuck, and consumes Claude Code's Bash tool as raw text. Argus replaces that with typed JSON state queried over MCP resources, structured command results from a stateful exec pane, a primary-lock with TTL'd heartbeat and a cryptographic break-glass admin CLI, and first-class stalled-state detection that catches the post-tool-error idle drop a 2026-05-13 PM-Hermes incident exposed as invisible to every existing monitor.

**v1 (Argus core) ships seven phases (A–G):** daemon foundation + plugin architecture core; hook injection + state observation + claimed-session model; bash exec wrapper; lifecycle primitives (close, interrupt, compact, primary-lock, stalled detection with autopsy, yield/reclaim); cross-session permissions (router-enforced; caller agent_id inferred from `X-Argus-Agent-Id` header); plugin extension points (six categories on a dual-plane sub-process architecture); and Hermes integration v1 as a consumer of the existing orchestrator admin socket.

**v1.5 (Phase H) ships the Workforce/Errand plugin** — the first formal Argus plugin and the urgent fast-follow that replaces Claude Code's Agent tool before Anthropic's per-token API billing transition (~2026-06-13). Errand spawns full CC sessions in per-parent hidden tmux sessions with three-layer instruction injection (universal template via `@<abs-path>`, per-dispatch Launch Context block, user prompt) and dual close-on-idle (Stop-hook threshold + Hermes completion message). Hermes is a hard required dependency for Workforce; the design intentionally avoids reinventing input-injection and instead inherits the Hermes wake-pump v5 mechanism in v2.

**Why now.** Anthropic is removing the Claude Code Agent / Teams capability around 2026-06-13 (~27 days from this plan's date). Argus v1.5 must ship before that date so the orchestration system retains a cross-session work-coordination primitive. v1 itself takes the time it needs; v1.5 is the deadline-driven piece. The plan's Phase Summary includes a documented v1.5 standalone-fallback (stub Argus, Option B) the CEO can trigger if v1 is not on track by Day 12 (2026-05-29).

**Verification posture.** Plan produced in Arranger normal mode (`use_gemini=true`; Gemini reachable). All feasibility audit items were either VERIFIED in the Dramaturg journal (18 items including the Hermes wake-pump v5 mechanism, dual-plane plugin architecture, and Python/SQLite/MCP foundations) or resolved during Phase 2 feasibility audit via Gemini queries and Anthropic docs lookup. Two items required design-mechanism precision corrections (Q5 hook ownership convention, Q9 plugin aggregation pattern) — both approved by CEO before phase structuring. No design conflicts requiring redesign were surfaced; sealed decisions and inviolable goal/use-case entries from the design's CEO Note 0 and Kyle Note 0b are carried through this plan as `<mandatory>` blocks.
</core>

<context>
**Consumer model.** This plan is consumed by CEO, PM-Argus, and TLs — not by Orchestrator or Copyist. Phase sections describe phase-level deliverables as strategic prose; TLs decompose into worker tasks at dispatch time. Phase sections still satisfy the standard self-containment requirements (Objective, Prerequisites, Implementation, Integration Points, Expected Outcomes, Testing Recommendations) so a TL reading only its assigned section has everything needed for sub-decomposition.

**Source artifacts the plan rests on:**
- Design doc: `docs/plans/designs/2026-05-16-argus-design.md` (843 lines; Dramaturg-complete; 10 Topics settled; CEO Note 0 items A/D/E/F/H + Kyle Note 0b items #1–#5 incorporated)
- Decision journal: `docs/plans/designs/decisions/argus/dramaturg-journal.md` (805 lines)
- Arranger journal: `docs/plans/designs/decisions/argus/arranger-journal.md` (Phase 1–4 decisions + audit findings with `Strength` markers)
- Cross-referenced: Hermes wake-pump v5 design (`~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`) — Argus v2 inherits this via Hermes-as-plugin migration

**Inviolable goal/use-case entries (carried verbatim from CEO + Kyle review):**
- Argus is NOT a Hermes / Sentinel / Aletheia / registry replacement. v3 registry absorption is gated on separate Hermes simplification.
- Argus does NOT make policy decisions — it surfaces signals; the supervisor (CEO/PM) decides recovery.
- Structured determinism is the load-bearing value (typed JSON state, not ANSI scrollback).
- Shell support is **zsh-primary**, not bash-only. Fish is deferred to v2.
- Five Kyle Note 0b items: stalled event emits ONCE per transition (no spam); `errand-instructions.md` is a UNIVERSAL template with per-dispatch data in a separate Launch Context layer; `parent_agent_id` is INFERRED from the caller's `X-Argus-Agent-Id` header (not passed as a tool argument); Crew/Crewmate (v2) are PERSISTENT — no auto-close-on-idle; Argus core NEVER ships input-injection — features needing it declare Hermes as a `dependencies.required` plugin.
</context>
</section>
<!-- /overview -->

<!-- phase-summary -->
<section id="phase-summary">
## Phase Summary

<core>
**8 phases total: A–G ship v1 (Argus core); H is v1.5 (Workforce/Errand plugin).** Phase ordering follows the design's Topic 10 settled build sequence (foundation-first waterfall with parallelization within phases).

**TL ownership (approved 2026-05-17, Hermes trace `08ce80a6a2bf427f`):** 8 parent TLs + 7 sub-TLs per `comms/2026-05-17-pm-argus-proposed-tl-split.md`. Each phase below names its TL(s); the integration-surface → TL-ownership canonical table is §5 of that proposal and is inherited verbatim into this plan's per-phase Integration Points subsections.

| Phase | Title | Hard deps | Owning TL(s) | Wall-clock (worker-days) |
|---|---|---|---|---|
| A | Daemon Foundation + Plugin Architecture Core | — | **TL-Daemon-Core** (sub-area `a1`); **TL-Plugin-Architecture / Plugin-Foundation** (sub-area `a2`) | 4–5 days (a1 + a2 sub-parallel) |
| B | Hook Injection + State Observation + Claimed-Session Model | A | **TL-Sessions** with sub-TLs **Hook-Injector** + **State-Observer** | 3–5 days |
| C | Bash Exec Wrapper | A | **TL-Bash-Exec** | 3–4 days |
| D | Lifecycle Primitives | B + A | **TL-Lifecycle** with sub-TLs **Stalled-Detection** + **Primary-Lock** | 4–6 days |
| E | Cross-Session Permissions | A + B | **TL-Permissions** | 2–3 days |
| F | Plugin Extension Points | A | **TL-Plugin-Architecture / Plugin-Extensions** | 4–6 days |
| G | Hermes Integration v1 (Consumer) | A + F | **TL-Hermes-Integration** | 2–4 days |
| H | Workforce / Errand Plugin (v1.5) | F + G | **TL-Workforce** with sub-TL **Errand-Instructions** (prose authoring) | 4–6 days |

**Critical path:** A → F → G → H (longest sequential dependency chain via plugin platform → Hermes consumer → Workforce). After A completes, B + C + F can run concurrently (three TLs maximum parallelism). After B and F complete, D and G can run concurrently. E (a thin router-enforcement layer) ships by F-completion and integrates everywhere.

**Wall-clock estimates (planning-fallacy aware):**
- **Optimistic** (2 TLs + 3 workers in parallel, mid of phase ranges): ~4.2 weeks. Anthropic deadline at Week 5.5 — comfortable fit including v1.5.
- **Realistic** (2 TLs + 2 workers, high end of phase ranges): ~7 weeks. v1.5 misses Anthropic deadline by ~1.5 weeks → activate v1.5 standalone-fallback.
- **Pessimistic** (1 TL + 2 workers, fully sequential + planning fallacy): ~8.5 weeks. v1.5 fallback required.

**v1.5 standalone-fallback (Option B — stub Argus).** Triggered if v1 is not on critical-path by **2026-05-29 (Day 12)**. Specifically: if Phase A is not complete + spike verified, Phase B and Phase F not at least 50% done, and Phase G design not clear by Day 12 → CEO activates compression: ship a minimal Argus core (A full + B partial + F minimum + G full + H full; defer C, most of D, and most of E to v1-completion post-deadline). This is a CEO-driven scope-compression call, not a plan-structural change — this plan describes the full v1 + v1.5 build; the fallback is captured here as a documented contingency.

**Sentinel multi-role retirement (cross-reference only — no re-litigation in this plan):**

| Sentinel role | Retirement gate | Source |
|---|---|---|
| Stalled-pattern-detector | Argus v1 ships + ≥1 week stable stalled detection | Argus design Phase B coexistence |
| `#SEND-KEYS` force-send (delivery watcher) | Hermes wake-pump v5 §11 7-day battle-test criteria | Hermes wake-pump v5 design |
| Permission-prompt force-submit-after-30s | **PERMANENT** | Argus design + Hermes v5 |
| Crashed-shell-on-foundation-paths recovery | **PERMANENT** | Argus design + Hermes v5 |
| Memory-injection layer | **PERMANENT** (agent self-awareness; defense in depth) | Argus design |

**Parallelization strategy at a glance:**
- Phase A internal: 2 workers can split a1 (daemon HTTP server + systemd + SQLite + Phase A spike) and a2 (plugin architecture core + manifest schema + control-plane RPC + lifecycle state machine) once interface contracts are sketched (~Day 1–2).
- Post-A: 3-way parallel B + C + F if 3 TLs available; 2 TLs serialize B+C while F runs alongside.
- Post-B+F: 2-way parallel D + G. E (thin enforcement, ~2–3 days, ~500 LOC) ships by F-completion.
- H is the v1.5 fast-follow; sequential after F+G.

**Phase A includes a single-day risk-mitigation spike** verifying GitHub issue #28293 (custom HTTP headers dropped on POST after the initial SSE handshake) and producing a URL-path identity fallback design ready for activation, regardless of spike outcome — CC version drift could regress header behavior in the future. The spike is inline within Phase A, not a separate phase.

**Cross-project dependency carried forward:** v1.5 Workforce has a HARD dependency on Hermes (`dependencies.required = ["hermes"]` in its plugin manifest). v1's Phase G (Hermes admin-socket consumer integration) is therefore not optional and not stretch — it is a Workforce prerequisite. The Phase H section enforces this with a `<mandatory>` block.
</core>
</section>
<!-- /phase-summary -->

<!-- phase:A -->
<section id="phase-A">
## Phase A: Daemon Foundation + Plugin Architecture Core

<core>
### Objective
Stand up the Argus daemon process and the plugin architecture's foundational protocol surface — a long-lived MCP-over-HTTP server backed by SQLite, a per-session token + identity model, and the manifest/RPC/lifecycle scaffolding every later phase plugs into. Phase A is the bottom of the stack on which every other phase depends.

### TL ownership
- **TL-Daemon-Core** owns sub-area `a1` (daemon foundation + identity model + Phase A spike). No sub-TLs.
- **TL-Plugin-Architecture** owns sub-area `a2` (plugin architecture protocol surface) with sub-TL **Plugin-Foundation**.

### Prerequisites
None — this is the foundation phase. External givens: Python 3.11+ available; `systemd` user-level service support; `tmux` ≥3.3a; project root at `/home/claude/Projects/kyle-projects/argus`.

### Implementation

<mandatory>
- **MCP server uses `mcp.server.lowlevel.Server` + Starlette + Uvicorn ASGI.** FastMCP is rejected because Argus needs `experimental_capabilities` access (the `notifications/claude/channel` extension) that FastMCP does not surface. Verified Phase 2 Q1.
- **Strategy 1 doctrine applies to every worker dispatched under this TL.** No pytest in worker scope of any kind — not "targeted single test," not "smoke check." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite verbatim in every worker brief.
- **Sonnet model for all implementation workers; Opus stays at PM/TL/review/docs layer.** Cost-control invariant.
- **Phase A spike is inline, not a separate phase.** TL-Daemon-Core owns the single-day GitHub-issue-#28293 header-drop verification and produces a URL-path identity fallback design that is ready-for-activation regardless of spike outcome (future CC version drift could regress header behavior).
- **All inviolable goal/use-case entries** (CEO Note 0 items A/D/E/F/H + Kyle Note 0b items #1–#5) are carried verbatim into downstream phases. Argus is NOT a Hermes/Sentinel/Aletheia/registry replacement; Argus does NOT make policy decisions (it surfaces signals; supervisor decides recovery); structured determinism is load-bearing; shell support is zsh-primary, not bash-only.
</mandatory>

**a1 — Daemon Foundation (TL-Daemon-Core).** The daemon is a Python systemd `Type=notify` service that signals readiness via `sd_notify` after the HTTP server is accepting connections and the SQLite database is open. The MCP server uses `mcp.server.lowlevel.Server` wrapped in Starlette + Uvicorn ASGI to expose the standard MCP tooling plane over TCP-localhost; ports bind only on loopback. Per-session authentication uses tokens issued at session launch: Argus mints a token, persists its sha256 hash in SQLite, writes the plaintext to a per-session tmpfile readable only by the launching user, and arranges for the spawned CC process to receive it via `${ARGUS_SESSION_TOKEN}` env-var expansion in that session's `.mcp.json` `headers` field (Phase 3 Decision 1: static `headers` for v1; `headersHelper` deferred to v2 for rotation-friendliness). Every MCP request validates `X-Argus-Token` server-side; identity (`X-Argus-Agent-Id`) is bound to the validated token by the registry — never trusted from the header alone. SQLite opens in WAL mode with `busy_timeout=5000`; the schema covers the registry (sessions, plugins), session state records, audit log, and retention buckets per design D17. The process supervisor runs in a dedicated OS thread (so SIGCHLD / `waitpid` work cleanly) and reaches the asyncio event loop via `asyncio.run_coroutine_threadsafe`; per-plugin sub-processes get `pdeathsig=SIGKILL` (`PR_SET_PDEATHSIG`) so an Argus daemon crash never leaves orphans. The Phase A spike (one worker-day) sends repeated POSTs after the initial SSE handshake to reproduce or refute GitHub #28293's header-drop behavior on the current CC version; regardless of outcome, the spike produces a URL-path identity fallback design (token-in-path under `/api/<token>/...`) ready for activation if header-drop is ever observed in production.

**a2 — Plugin Architecture Core (TL-Plugin-Architecture / Plugin-Foundation).** This sub-TL builds the dual-plane sub-process plugin architecture's protocol surface: the TOML plugin manifest (`argus-plugin.toml`) validated through Pydantic v2 with `Discriminator` tagged unions for capability variants, `Field(default_factory=...)` for mutable defaults, and `strict=True` coercion guards; `tomllib` (stdlib in Python 3.11+) for reads and `tomli-w` for writes. Alongside the standard MCP tooling plane (handled by each plugin's own SDK server), every plugin runs a control-plane RPC channel over ZeroMQ Unix Domain Sockets with a defined schema for lifecycle (REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN), events (SUBSCRIBE_EVENT / EVENT_BROADCAST), middleware (MIDDLEWARE_REGISTER / MIDDLEWARE_INVOKE / MIDDLEWARE_REPLY), and tmux session ops (CLAIM_SESSION / SPAWN_TMUX_SESSION / RELEASE_SESSION). The plugin lifecycle state machine implements `discovered → pending → spawning → healthy ⇄ draining → dead` plus failed-backoff and disabled terminal states; a dependency graph topological sort with cyclic-dep detection enforces start order (hard deps block; soft deps yield to `lifecycle.priority` tiebreaks); restart-with-exponential-backoff is 1s → 2s → 4s, capped at 5min, with max 5 restarts/minute then forced disabled; and an admin CLI (`argus-ctl upgrade-plugin / rollback-plugin`) supports upgrade-with-rollback. Stdio multiplexing across plugin sub-processes is kept safe by draining `stderr` (avoids deadlock), forcing `PYTHONUNBUFFERED=1`, and using the SDK's `stdio_client` for line-delimited JSON framing. Plugin permission enforcement is deferred to the aggregator layer in Phase F — plugins NEVER have ambient authority; every plugin call is on behalf of a specific caller via signed/sealed caller context.

<guidance>
Sub-areas a1 and a2 can run sub-parallel once interface contracts (process-supervisor API surface, SQLite connection pool semantics, control-plane socket creation hooks) are sketched in the first day. TL-Daemon-Core and TL-Plugin-Architecture are encouraged to converge on those interfaces in a brief joint design memo on Day 1 before parallelizing worker dispatch. The Phase A spike should be dispatched by TL-Daemon-Core to a single worker as the first task — its outcome (header-drop yes/no) is non-blocking for a1+a2 development but informs the identity-model decision for downstream B+E+H.
</guidance>

### Integration Points
Per TL split proposal §5 (canonical mapping — inherited verbatim):

| # | Integration surface | This phase's role | Downstream consumers |
|---|---|---|---|
| 1 | Plugin manifest schema with `hook_contributions` field | **Defined here** (a2) | TL-Sessions (B), TL-Workforce (H) |
| 2 | SDK-client aggregator API | **Lifecycle + manifest defined here** (a2); aggregator built in F | TL-Hermes-Integration (G), TL-Workforce (H) |
| 4 | `X-Argus-Token` validation everywhere | **Token issuance + storage owned here** (a1); enforcement in E | TL-Sessions (B), TL-Plugin-Architecture (F), TL-Workforce (H) |

A1 outputs: `argus/daemon/server.py`, `argus/daemon/systemd_notify.py`, `argus/daemon/token_issuer.py`, `argus/db/schema.py` (registry + audit + retention tables), Phase A spike report + URL-path fallback design memo.

A2 outputs: `argus/plugin/manifest.py`, `argus/plugin/control_plane.py`, `argus/plugin/supervisor.py`, `argus/plugin/state_machine.py`.

### Expected Outcomes
- Daemon starts under systemd; `sd_notify` fires after HTTP server + SQLite are ready.
- An empty MCP-over-HTTP server accepts authenticated requests on TCP-localhost with `X-Argus-Token` validation; unauthenticated requests reject with explicit MCP error.
- A reference plugin manifest validates through the Pydantic v2 schema and round-trips through `tomllib` / `tomli-w`.
- A stub plugin process REGISTERs over the ZMQ-over-UDS control plane and reaches `healthy` in the lifecycle state machine.
- Phase A spike report exists; URL-path fallback design memo exists regardless of spike outcome.

### Testing Recommendations
Per Strategy 1 doctrine: tests live in `tests/` and run in CI only. No worker invokes `pytest`. Pre-CI verification (every commit) = `ruff check` + `pyright` + `git diff --cached --stat`. Coverage targets and test execution are CI-side concerns; TL leads do not chase local test runs as part of worker workflow.
</core>
</section>
<!-- /phase:A -->

<!-- conductor-review:A -->
<section id="conductor-review-A">
## Conductor Review: Post-Phase A

<core>
### Verification Checklist

<mandatory>All checklist items must pass before proceeding to Phase B / C / F (which run parallel after A).</mandatory>

- [ ] Daemon registers with systemd under `Type=notify`; `systemctl --user status argus` reports `active (running)` and `sd_notify` was observed in the unit's journal.
- [ ] MCP-over-HTTP server uses `mcp.server.lowlevel.Server` (NOT FastMCP); responds on TCP-localhost; unauthenticated requests reject with explicit MCP error.
- [ ] `${ARGUS_SESSION_TOKEN}` env-var expansion through `.mcp.json` `headers` works end-to-end for at least one spawned reference session — validation hits the daemon and is accepted.
- [ ] SQLite database opens in WAL mode with `busy_timeout=5000`; migrations applied; registry / audit / retention tables present.
- [ ] Process supervisor thread starts; `pdeathsig=SIGKILL` confirmed on a stub plugin sub-process (kill parent daemon → child plugin terminated automatically).
- [ ] Phase A spike report exists at `docs/plans/spikes/phase-a-header-drop.md` with explicit verdict (header-drop reproducible? yes / no / inconclusive on the current CC version).
- [ ] URL-path identity fallback design memo exists regardless of spike outcome, and is reviewable for future activation.
- [ ] Reference plugin manifest at `argus-plugin.toml` validates through Pydantic v2 schema; Discriminator union resolves correctly for at least two capability variants.
- [ ] Control-plane ZMQ-over-UDS RPC round-trips REGISTER / HEALTH_CHECK / DRAIN / SHUTDOWN for a stub plugin.
- [ ] Plugin lifecycle state machine transitions discovered → pending → spawning → healthy on the stub plugin; exponential-backoff restart kicks in when stub plugin crashes; disabled state reached after `max_restart_per_minute=5`.
- [ ] `argus-ctl upgrade-plugin / rollback-plugin` round-trip on the stub plugin succeeds.
- [ ] CI is green: `ruff check` clean; `pyright` clean; no local test execution committed.

### Known Risks

- **Spike outcome:** if GitHub #28293 reproduces on the current CC version, URL-path fallback must be activated before Phase B's claimed-session model depends on per-session identity. If not reproducible, URL-path fallback stays designed-but-deferred and TL-Sessions consumes the header-based identity model in Phase B.
- **Stdio multiplexing edge:** if any plugin sub-process emits non-UTF-8 bytes on `stdout`, line-delimited JSON framing breaks. TL-Plugin-Architecture / Plugin-Extensions should add a defensive decoder + error event emission for the aggregator (deferred to Phase F build but flagged here).
- **SQLite WAL on shared FS:** Argus does NOT support shared-FS deployments in v1; this is documented but not enforced. v2 may add an explicit check.

### Guidance for Phase B / C / F (parallel kickoff)

<guidance>
After Phase A clears this review, three parallel TL kickoffs are unblocked: TL-Sessions (B), TL-Bash-Exec (C), TL-Plugin-Architecture / Plugin-Extensions (F). Each TL lead should run `/lethe compact` (or equivalent context-cleanup) before beginning their phase to release Phase A debugging context from their session. The plugin manifest schema (integration surface #1) and SDK-client aggregator lifecycle (integration surface #2) defined in A.a2 are consumed contracts from this point onward — Plugin-Extensions builds the aggregator; Sessions and Workforce read the `hook_contributions` field. No backward-incompatible changes to the manifest schema are permitted after this review without an explicit revision gate from PM-Argus.
</guidance>
</core>
</section>
<!-- /conductor-review:A -->

<!-- phase:B -->
<section id="phase-B">
## Phase B: Hook Injection + State Observation + Claimed-Session Model

<core>
### Objective
Make Argus present in every managed CC session: inject Argus-owned hook entries into each session's `.claude/settings.json`, expose an HTTP endpoint that receives hook events, observe live session state via a hybrid `ps -t` + hook-event source-of-truth, and define the claimed-session model that determines which tmux sessions Argus governs.

### TL ownership
- **TL-Sessions** owns the parent surface, with sub-TLs:
  - **Sub-TL Hook-Injector** — `.claude/settings.json` writing, HTTP POST endpoint, claim CLI.
  - **Sub-TL State-Observer** — hook-event consumption, `ps -t` correlation, pane classification, hooks-drift detection.

### Prerequisites
- Phase A complete: daemon running, MCP-over-HTTP server accepting authenticated requests, registry schema present, token issuance working.
- `${ARGUS_SESSION_TOKEN}` env-var expansion verified via the Phase A reference session.

### Implementation

<mandatory>
- **Hook injection uses Option B command-path ownership convention.** Argus identifies its own matcher-group entries via the `command` field path prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`. The `argus-` prefix lives in the script name, NOT the hook name. User-defined hooks not matching this prefix are untouched. CEO-approved Phase 2→3.
- **Stalled event emits ONCE per state transition** (Kyle Note #1). Re-firing requires the session to leave stalled state first. This applies to the State-Observer's emission discipline even though the stalled detector itself is built in Phase D — the event schema and once-per-transition contract are defined here.
- **`X-Argus-Token` validation on every hook POST.** No anonymous POSTs reach the hook endpoint. Identity (`X-Argus-Agent-Id`) is bound to the validated token in the registry, never trusted from the header alone.
- **Authoritative state hybrid:** `ps -t pane_tty` is authoritative for liveness (alive / dead / zombie); hook events are authoritative for semantic state (PreToolUse / PostToolUse / Stop / UserPromptSubmit / Notification / TodoWrite). Disagreement persisting >5s emits `state_diverged`.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`.
- **Sonnet workers** for all implementation work under this TL; Opus stays at PM/TL/review/docs layer.
</mandatory>

<!-- danger-file: .claude/settings.json shared-with="phase:F,H" -->

**Hook-Injector sub-TL.** This sub-TL owns `.claude/settings.json` writes — the single most contested shared danger file in Argus (also touched by Phase F plugin contributions and Phase H Workforce). The writer is JSON-manipulation-careful: it reads the file, merges Argus matcher-group entries (keyed by `command` path prefix) into the existing event-keys structure (`PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `Notification`, plus `TodoWrite` via Pre/Post), and writes atomically (temp file + rename). The Argus-owned entries are identified by `command` field pointing at `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`; user-defined entries are preserved verbatim. The HTTP POST endpoint at `/hooks/event` on the main Argus HTTP server accepts hook events from managed CC sessions; every POST validates `X-Argus-Token` and carries `X-Argus-Agent-Id` for registry binding. The claimed-session model has three roots: a root claim at CEO launch (Argus claims the CEO's tmux session and all descendants automatically); auto-claim on Argus-spawned tmux sessions (e.g., when Workforce spawns an errand pane in v1.5); and manual `argus-ctl claim-session / release-session` for ad-hoc claims. Vanished sessions are NEVER auto-reclaimed by name — explicit operator action required. Hooks-drift detection scans claimed sessions periodically for missing Argus matcher groups and re-injects on detect, emitting `hooks_drifted` event so the supervisor sees the recovery happen.

**State-Observer sub-TL.** This sub-TL is "Argus's eyes." It consumes hook events from the POST endpoint and correlates with `ps -t pane_tty` for ground-truth liveness. The classification pipeline labels each pane within a claimed session: `present:cc-managed` (CC process detected + Argus hooks responding); `present:user-interactive` (shell process detected via pattern match — bash, zsh, fish); `present:rogue` (non-Argus CC session detected — direct-notify-CEO as a security signal because an un-hooked CC is opaque to Argus); `present:unknown` (unclassifiable). The disagreement-adjudication rule fires when hook events suggest one state but `ps -t` reports another for >5s — emit `state_diverged` for supervisor review. The daemon-restart reconciliation path walks the SQLite registry on startup, re-runs `ps -t` checks on every previously-claimed session, and emits `daemon_restarted` with a per-session status report so subscribers can resync. Hooks-drift detection lives partly here (scanning logic) and partly in Hook-Injector (re-injection mechanism) — the two sub-TLs share an event contract but not implementation.

<guidance>
The two sub-TLs share the parent TL's CC-session-presence mental model but have substantively different daily work: Hook-Injector is JSON-merge + Option B convention enforcement; State-Observer is event-stream consumption + classification logic + cross-source disagreement adjudication. Both sub-TLs should converge on the `state_diverged` and `hooks_drifted` event schemas in a brief joint design memo before parallelizing — those are the cross-sub-TL contracts. The `present:rogue` classification's direct-notify-CEO path needs an explicit unit-test pathway in CI (mock un-hooked CC → expect notification emission) because the security implication is high and the failure mode is silent.
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Downstream consumers |
|---|---|---|---|
| 1 | Plugin manifest `hook_contributions` field | **Consumed here** (Hook-Injector aggregates contributions into `.claude/settings.json`) | Defined in A.a2; contributed-to by F + H |
| 3 | State observation events → stalled detection | **Publisher** (State-Observer emits events; stalled-event schema defined here) | TL-Lifecycle / Stalled-Detection (consumer in D) |
| 6 | `.claude/settings.json` ownership convention | **Sole writer** (Hook-Injector) | TL-Plugin-Architecture / Plugin-Extensions (F), TL-Workforce (H) — contribute intent via control-plane RPC |

B outputs: `argus/hooks/injector.py`, `argus/hooks/post_endpoint.py`, `argus/state/observer.py`, `argus/state/classifier.py`, `argus/state/drift_detector.py`, `argus/claim/manager.py`, `argus/claim/cli.py`, `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh` script set.

### Expected Outcomes
- Argus matcher-group entries injected into a reference CC session's `.claude/settings.json` without disturbing existing user-defined hooks.
- Hook events from the reference session POST successfully to `/hooks/event` with `X-Argus-Token` validation passing.
- `ps -t pane_tty` liveness data correlates with hook events in the State-Observer; `state_diverged` fires correctly on injected disagreement.
- Claim CLI (`argus-ctl claim-session / release-session`) round-trips on a stub tmux session.
- Hooks-drift detection re-injects after `.claude/settings.json` is hand-edited to remove Argus entries; `hooks_drifted` event observable.
- Pane classification labels the four states correctly across a curated test matrix of pane contents.

### Testing Recommendations
Per Strategy 1 doctrine: tests in `tests/`, CI-only. The `present:rogue` security path warrants explicit CI coverage (mock un-hooked CC → expect direct-notify emission). Pre-CI verification (every commit): `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:B -->

<!-- conductor-review:B -->
<section id="conductor-review-B">
## Conductor Review: Post-Phase B

<core>
### Verification Checklist

<mandatory>All checklist items must pass before Phase D begins (D consumes Phase B's state events).</mandatory>

- [ ] Argus matcher-group entries present in a reference session's `.claude/settings.json`; pre-existing user-defined entries preserved verbatim; Argus entries identifiable via `command` path prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`.
- [ ] HTTP POST `/hooks/event` rejects unauthenticated requests; accepts requests with valid `X-Argus-Token`; binds `X-Argus-Agent-Id` to validated token in registry.
- [ ] State-Observer correlates `ps -t pane_tty` liveness with hook-event semantic state; `state_diverged` fires on injected disagreement persisting >5s.
- [ ] Stalled-event schema is defined and emits ONCE per state transition (Kyle Note #1). Re-firing only after the session leaves stalled state. (Stalled-detector logic ships in Phase D; the contract is locked here.)
- [ ] Claim CLI (`argus-ctl claim-session / release-session`) round-trips on a stub tmux session; vanished sessions are NOT auto-reclaimed by name.
- [ ] Hooks-drift detection re-injects after manual removal of Argus matcher groups from `.claude/settings.json`; `hooks_drifted` event observable.
- [ ] Pane classifier produces `present:cc-managed` / `present:user-interactive` / `present:rogue` / `present:unknown` correctly across the test matrix.
- [ ] `present:rogue` path direct-notifies CEO; CI test exercises this path.
- [ ] Daemon-restart reconciliation walks registry, re-runs `ps -t` checks, emits `daemon_restarted` with per-session status report.
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Settings-file ownership race:** if a user (or plugin) edits `.claude/settings.json` while Argus is mid-write, partial corruption is possible. Atomic write (temp + rename) is required; reads should re-validate JSON shape before merge. If corruption is ever observed in audit log, a recovery path (auto-restore from registry-cached last-known-good) needs to be added in v2.
- **Rogue-CC false positives:** an un-hooked CC session spawned for diagnostic purposes by the operator may trip the `present:rogue` direct-notify. The path is intentionally noisy in v1 — false positives are preferred over silent un-hooked CC sessions. A future suppression list is documented but not built in v1.
- **Hook-event volume:** `PreToolUse` / `PostToolUse` events fire on every tool call; the POST endpoint must handle bursts without backpressure-blocking the CC session. Async handler + bounded internal queue; document max throughput envelope at end of Phase B.

### Sentinel multi-role retirement cross-reference

Per design Phase B coexistence: Sentinel role 1 (stalled-pattern-detector) retires when Argus v1 ships AND ≥1 week of stable stalled-detection in production. This phase locks the stalled-event contract; the actual retirement gate is the Conductor's call after Phase D + production observation.

### Guidance for Phase D

<guidance>
Phase D consumes the stalled-event schema defined here. TL-Lifecycle / Sub-TL Stalled-Detection should NOT re-design the event schema — it is locked at the Phase B conductor-review gate. Run `/lethe compact` before starting D to release B-debugging context. The `state_diverged` event also informs Lifecycle's recovery decisions, but no action is taken in D on `state_diverged` directly — the supervisor (CEO/PM) decides per inviolable goal "Argus surfaces signals; supervisor decides recovery."
</guidance>
</core>
</section>
<!-- /conductor-review:B -->

<!-- phase:C -->
<section id="phase-C">
## Phase C: Bash Exec Wrapper

<core>
### Objective
Replace CC's Bash-tool-as-raw-text with a stateful exec pane per managed CC session — structured command results with sentinel-bracketed output capture, explicit PWD/env tracking, interactive-command detection, signal escalation discipline, and bounded output with full-output resource fallback.

### TL ownership
- **TL-Bash-Exec** owns the entire phase. No sub-TLs — single coherent surface (~3–4 worker-days, ~1k LOC); a sub-TL would not capture distinct-enough context to warrant the overhead.

### Prerequisites
- Phase A complete: daemon, MCP server, SQLite registry, token issuance.
- Phase B is NOT a hard prerequisite — Phase C can run parallel with B. The two phases meet at integration time: Bash-Exec results are exposed via MCP resources that consumers (TLs, plugins) can query independent of B's hook-event stream.

### Implementation

<mandatory>
- **Shell support is zsh-primary.** Patterns must work in both bash AND zsh because user environments vary. Fish is deferred to v2. Top-of-Doc Note 1 from the design.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers.**
</mandatory>

**Stateful exec pane mechanics.** Each managed CC session gets a lazy-spawned tmux exec pane on first `run_command` call. The pane runs an interactive shell (zsh-primary; bash compatible). Commands are queued serially per session — concurrent calls queue rather than parallelize, because bash/zsh are unsafe for concurrent writes to one shell. Output capture uses sentinel-bracketed regions: Argus writes a unique opening sentinel (e.g., `__ARGUS_BEGIN_<cmd-id>__`), the user's command, and a unique closing sentinel (`__ARGUS_END_<cmd-id>__ exit=$?`), and `tmux pipe-pane` streams the pane to a per-command file from which Argus extracts the bracketed region. This pattern is proven by the `bnomei/tmux-mcp` reference implementation and avoids ANSI/scrollback parsing.

**Explicit PWD and env tracking.** After every command, Argus emits a POSIX-portable echo block: `printf "__ARGUS_PWD=%s\n" "$PWD"; printf "__ARGUS_ENVHASH=%s\n" "$(env | sha256sum)"`. Both forms work identically in bash and zsh. PWD is parsed and stored per-session in the registry; env-hash is compared against the previous value and a `session_env_changed` event emits on change so downstream observers can react (e.g., re-loading a `direnv` profile would change the hash). The env is NOT serialized — only its hash — because env contents may include sensitive values.

**Interactive-command detection.** A config-driven pattern list identifies blocking interactive prompts: `Password:`, `[y/N]`, `(continue)`, `Enter passphrase`, `Are you sure?`, plus operator-extensible additions. The detector also triggers on a 15-second no-output threshold (silent wait may indicate a hidden prompt). On detection, Argus emits `interactive_blocked` with `probable_cause` (matched pattern or "silent_15s") and explicitly NO auto-recovery — the supervisor (CEO/PM/TL) decides whether to send input, cancel, or escalate. This is the inviolable goal "Argus surfaces signals; supervisor decides recovery."

**Signal escalation discipline.** `cancel_command` sends SIGTERM to the command's process group; if the process is still alive 5 seconds later, escalate to SIGKILL. `interrupt_session` is distinct — it sends Ctrl+C to the CC pane (not the exec pane) and is owned by Phase D, but the contract is locked here so Bash-Exec and Lifecycle do not race on signal routing.

**Output bounding and full-output resource.** Each command result truncates at 500 lines with `output_truncated: true, total_lines: <n>` flags in the response. Full output is available via two routes: `tail_command(cmd_id, lines=N)` for incremental tail, and `mcp://commands/{id}/full_output` MCP resource for whole-output URL-style access. Background processes spawned during a command (e.g., `npm run dev &`) are tracked via `pgrep --parent` and exposed at `mcp://sessions/{id}/background_procs`; they survive across `run_command` invocations until explicitly terminated.

<guidance>
The seven settled patterns map roughly 1:1 to source files: lazy exec pane spawn (`argus/exec/pane.py`), sentinel-bracketed capture (`argus/exec/capture.py`), PWD/env tracking (`argus/exec/state_echo.py`), interactive detection (`argus/exec/interactive_detector.py`), signal escalation (`argus/exec/signals.py`), output truncation + full-output resource (`argus/exec/output.py`), background-proc tracking (`argus/exec/bg_procs.py`). The seventh — serial-queue dispatch — lives in `argus/exec/queue.py` and is the orchestration glue.
</guidance>

### Integration Points

C is integrationally light — it produces MCP resources/tools consumed by TLs and plugins but does not write to shared danger files. Per TL split proposal §5, C does not own any of the eight numbered integration surfaces — it is a peer-consumable subsystem.

C outputs: `argus/exec/pane.py`, `argus/exec/capture.py`, `argus/exec/state_echo.py`, `argus/exec/interactive_detector.py`, `argus/exec/signals.py`, `argus/exec/output.py`, `argus/exec/bg_procs.py`, `argus/exec/queue.py`. New MCP tools: `run_command(session_id, command, timeout?)`, `cancel_command(cmd_id)`, `tail_command(cmd_id, lines?)`. New MCP resources: `mcp://commands/{id}/full_output`, `mcp://sessions/{id}/background_procs`. New events: `session_env_changed`, `interactive_blocked`, `command_started`, `command_completed`, `command_canceled`.

### Expected Outcomes
- A managed CC session can invoke `run_command(...)` and receive structured results (`stdout`, `exit_code`, `pwd`, `env_hash`, `truncated`, `total_lines`).
- Sentinel-bracketed output capture is reliable across at least 100 sequential commands in both bash and zsh shells.
- `interactive_blocked` fires correctly on a curated test matrix (apt prompt; ssh passphrase; npm interactive scaffold).
- `cancel_command` SIGTERMs cleanly; SIGKILL-after-5s kicks in on a `trap '' TERM` test command.
- `mcp://commands/{id}/full_output` returns complete output for a 5k-line command.
- Background processes survive across `run_command` invocations; visible at `mcp://sessions/{id}/background_procs`.

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. The shell-portability test matrix (bash + zsh × 7 pattern groups) needs explicit CI coverage. Pre-CI verification: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:C -->

<!-- conductor-review:C -->
<section id="conductor-review-C">
## Conductor Review: Post-Phase C

<core>
### Verification Checklist

<mandatory>All checklist items must pass before TL-Bash-Exec's track is considered complete. Phase C does not block any other phase directly except via the integration-time consumability of its MCP resources.</mandatory>

- [ ] `run_command(...)` returns structured results from a managed CC session; result fields include `stdout`, `exit_code`, `pwd`, `env_hash`, `truncated`, `total_lines`.
- [ ] Sentinel-bracketed capture is reliable across 100 sequential commands in BOTH bash and zsh.
- [ ] `printf "__ARGUS_PWD=%s\n" "$PWD"` and `printf "__ARGUS_ENVHASH=%s\n" "$(env | sha256sum)"` produce equivalent output in bash and zsh (POSIX-portable verified).
- [ ] `session_env_changed` event fires when env-hash changes between commands.
- [ ] `interactive_blocked` fires on apt prompt (matched pattern); on ssh passphrase prompt; on 15s silent-wait test.
- [ ] No auto-recovery on `interactive_blocked` — event emits, supervisor is notified, NO further action taken by Argus (per inviolable goal).
- [ ] `cancel_command` SIGTERMs the target process group; SIGKILL-after-5s kicks in on a `trap '' TERM` test.
- [ ] `interrupt_session` contract is documented and routes to CC pane (not exec pane) — actual implementation in Phase D, but the routing contract is locked here.
- [ ] Output truncation at 500 lines with `output_truncated: true, total_lines: <n>` in result.
- [ ] `tail_command(cmd_id, lines=N)` returns incremental tail.
- [ ] `mcp://commands/{id}/full_output` resource returns complete output for a 5k-line command.
- [ ] `mcp://sessions/{id}/background_procs` reflects `pgrep --parent` output; background `npm run dev &` survives across `run_command` invocations.
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Sentinel collision:** if a user's command output literally contains the bracket sentinel string, capture breaks. Sentinels include a per-command UUID suffix to make collision probabilistically impossible in practice; document the invariant and trust the math.
- **Pipe-pane file lifecycle:** per-command pipe-pane files must be cleaned up promptly (close pipe-pane after sentinel-end seen, then delete). A leak path here grows `/tmp` over long sessions.
- **Background-proc PID reuse:** `pgrep --parent` returns current PIDs; PID reuse after a long-running session means stale entries may resurface. The registry should track (PID, start-time) pairs, not bare PIDs, to detect reuse.

### Guidance for downstream consumers

<guidance>
Phase D's `interrupt_session` uses Phase C's signal-routing contract (Ctrl+C → CC pane, not exec pane). Phase F's plugin tools may call `run_command` via the aggregator with proper caller-context forwarding (Phase E's permission rules apply). Phase H's Workforce uses `run_command` only inside a dispatched errand, never directly from the dispatch flow — errand spawning is via tmux session ops on the control plane, not via the bash-exec wrapper.
</guidance>
</core>
</section>
<!-- /conductor-review:C -->

<!-- phase:D -->
<section id="phase-D">
## Phase D: Lifecycle Primitives

<core>
### Objective
Provide the full session-lifecycle command surface — graceful close, interrupt, compact, primary-lock with cryptographic break-glass admin recovery, stalled-state detection with autopsy snapshot, and yield/reclaim ("Take the Wheel"). This is the phase where Argus becomes a recovery substrate rather than just an observer.

### TL ownership
- **TL-Lifecycle** owns the parent surface (close / interrupt / compact / yield / reclaim mechanics), with sub-TLs:
  - **Sub-TL Stalled-Detection** — Stop-hook correlation, threshold logic, autopsy snapshot generation, once-per-transition discipline.
  - **Sub-TL Primary-Lock** — heartbeat + TTL, break-glass token cryptography, `argus-ctl` admin CLI for recovery.

### Prerequisites
- Phase A complete: daemon, registry, audit log.
- Phase B complete: state-observation hybrid, claimed-session model, stalled-event schema (defined in B, consumed in D).
- Phase C may run in parallel or before; D's `interrupt_session` consumes C's signal-routing contract (Ctrl+C → CC pane).

### Implementation

<mandatory>
- **Stalled event emits ONCE per state transition** (Kyle Note #1). Re-firing requires the session to leave stalled state first. No spam. The transition tracker lives in `argus/lifecycle/stalled.py` and the registry persists the current stalled-flag per session.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers.**
- **All recovery decisions are surfaced, not made.** Argus emits `session_stalled`, `primary_lost`, `autopsy_ready` events; CEO/PM decides whether to compact, kill, reclaim, or do nothing. The inviolable goal "Argus does NOT make policy decisions" is structurally enforced — D ships the mechanisms, not the policies.
</mandatory>

**Parent TL: session-signal commands.** `close_session(agent_id, graceful=true)` issues `/exit` to a CC session (via send-keys) or sends the appropriate exit signal to a bash session, waits up to 10 seconds for the process to terminate, then process-group-kills via `setsid` + `kill(-pid)` per design D11. A `force=true` variant skips the graceful step and process-group-kills immediately. `interrupt_session(agent_id)` routes Ctrl+C to the CC pane (per Phase C contract — NOT the exec pane). `compact_session(agent_id)` sends `/compact` via tmux send-keys carrying the `#SEND-KEYS` tag invariant — this preserves Sentinel's send-key-watcher coexistence during the multi-week proof window before Sentinel role 2 retires. `yield_session(agent_id)` is the primary-auth-required handoff initiation; `argus-ctl reclaim-session` is the break-glass-auth admin override. All four commands write to the audit log with caller context, target session, command type, and outcome.

**Sub-TL Stalled-Detection.** The detector observes hook events from Phase B's State-Observer and tracks per-session state-machine transitions. A session is `stalled` when: (a) the most recent hook event was a `Stop`, (b) at least one TodoWrite entry is in `in_progress` status, (c) the session is NOT blocked-on-user-input (no Notification event pending), AND (d) the role-configurable idle threshold has elapsed since `Stop` (default 60s for PM/TL/Specialist/Worker; CEO=off — CEO sessions are user-controlled and stalled-detection would be noise; Errand=N/A — errands close-on-idle instead, via Phase H's dual close-on-idle). On transition to stalled, the detector emits `session_stalled(agent_id, since, role, threshold_used)` ONCE and writes an autopsy snapshot to `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json` containing: last ~200 lines of `tmux capture-pane -p`, `last_tool_result` (from registry), `current_tool` (from registry), pending-TodoWrite mirror, last ~10 hook events. The autopsy is read-only for supervisors; Argus does not analyze it. On transition out of stalled (any subsequent activity: PostToolUse, UserPromptSubmit, etc.), the per-session stalled-flag clears, allowing the event to re-fire on the next future transition. This is the once-per-transition discipline.

**Sub-TL Primary-Lock.** The primary-lock is the mechanism that lets one CEO instance own authority over the system at a time. A `primary` record in SQLite carries `agent_id`, `claimed_at`, `last_heartbeat`. The primary heartbeats every 10 seconds via `argus-ctl heartbeat` (or programmatic API); 3 consecutive misses (30s TTL) mark the primary `eligible_for_auto_release`. Before any auto-release, the takeover candidate performs a final liveness double-check via `ps -t pane_tty` on the primary's tmux pane — if the primary process is observably alive but heartbeat is stuck (e.g., suspended), auto-release is denied and `primary_takeover_blocked` event emits for operator review. The cryptographic break-glass token is a ≥32-byte random value; its sha256 hash is stored in SQLite, and the plaintext lives at `/etc/argus/break-glass.token` mode 0400 owned by root or `argus-admin` group. The token is NEVER logged (audit log records the use, not the value). Rotation invalidates the previous hash immediately. The break-glass-auth CLI subcommands are `argus-ctl reclaim-session`, `argus-ctl force-release-primary`, and `argus-ctl rotate-break-glass`. Yield/reclaim ("Take the Wheel") splits authority: primary-auth alone can YIELD (a primary voluntarily handing off); break-glass-auth alone can RECLAIM (an operator forcibly recovering a crashed-primary state).

<guidance>
The two sub-TLs share the parent TL's lifecycle mental model but have distinct daily-work textures. Stalled-Detection is event-correlation + forensic-snapshot generation — the sub-TL lead's loaded context is hook-event semantics, role-table thresholds, autopsy file layout, and once-per-transition state-machine discipline. Primary-Lock is security-adjacent cryptography + heartbeat protocol — token entropy, sha256 hashing, mode-0400 file ownership, rotation semantics, and recovery CLI. The two sub-TLs converge only at the audit log (both write recovery-relevant events) and at the registry schema (both add fields). They should jointly review the audit-log schema additions in a brief design memo before parallelizing.
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Downstream consumers / dependents |
|---|---|---|---|
| 3 | State observation events → stalled detection | **Consumer** (Stalled-Detection) — schema locked in B | Phase H Workforce subscribes to `session_stalled` for errand auto-close decision support |
| 7 | Permission walk uses denormalized `parent_id` | **Consumer** (break-glass-auth path uses primary-OR-break-glass rule; not parent walk) | Permission walk owned by E; D consumes via the standard caller-context contract |

D outputs: `argus/lifecycle/close.py`, `argus/lifecycle/interrupt.py`, `argus/lifecycle/compact.py`, `argus/lifecycle/stalled.py`, `argus/lifecycle/autopsy.py`, `argus/lifecycle/primary_lock.py`, `argus/lifecycle/break_glass.py`, `argus/lifecycle/yield_reclaim.py`, `argus-ctl` admin CLI subcommands. New MCP tools: `close_session`, `interrupt_session`, `compact_session`, `yield_session`. New events: `session_stalled`, `autopsy_ready`, `primary_lost`, `primary_takeover_blocked`, `session_closed`, `session_compacted`, `session_yielded`, `session_reclaimed`.

### Expected Outcomes
- `close_session` graceful + force paths both work; audit log records every invocation.
- `interrupt_session` routes Ctrl+C to CC pane (verified via Phase C contract).
- `compact_session` send-keys `/compact` with `#SEND-KEYS` tag — Sentinel coexists.
- `session_stalled` fires ONCE per transition; autopsy snapshot written to disk; clear-on-activity verified.
- Role-configurable threshold table applied correctly (PM/TL/Specialist/Worker=60s; CEO=off; Errand=N/A).
- Primary-lock heartbeat + 30s TTL + final-liveness-check round-trips on a kill -STOP test (suspended primary should NOT be auto-released; `primary_takeover_blocked` emits).
- Break-glass token at `/etc/argus/break-glass.token` mode 0400; rotation invalidates previous hash; never logged.
- `argus-ctl reclaim-session` and `argus-ctl force-release-primary` succeed only with valid break-glass token.

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. The once-per-transition discipline needs explicit CI coverage (inject Stop event → assert one `session_stalled`; inject activity → inject Stop again → assert second `session_stalled` fires). The suspended-primary path (SIGSTOP + heartbeat timeout) is a critical test case. Pre-CI verification: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:D -->

<!-- conductor-review:D -->
<section id="conductor-review-D">
## Conductor Review: Post-Phase D

<core>
### Verification Checklist

<mandatory>All checklist items must pass before Phase D is considered complete. Phase H consumes `session_stalled` for Workforce close-on-idle Signal A.</mandatory>

- [ ] `close_session(agent_id, graceful=true)` issues `/exit` for CC; waits 10s; process-group-kills via `setsid` + `kill(-pid)` if needed. `force=true` skips graceful.
- [ ] `interrupt_session` routes Ctrl+C to CC pane (NOT exec pane).
- [ ] `compact_session` send-keys `/compact` with `#SEND-KEYS` tag invariant preserved.
- [ ] `session_stalled` fires ONCE per state transition (Kyle Note #1) — verified via inject-Stop → assert-one-event → inject-activity → inject-Stop-again → assert-second-event CI test.
- [ ] Role-configurable threshold table applied: PM/TL/Specialist/Worker=60s default; CEO=off; Errand=N/A. Overrides configurable per session at claim time.
- [ ] Autopsy snapshot written to `~/.argus/sessions/<agent_id>/stalled-<timestamp>.json` containing the six required fields (200 pane lines, last_tool_result, current_tool, TodoWrite mirror, last 10 hook events, plus metadata).
- [ ] Primary-lock heartbeat + 30s TTL + final-liveness-check works on a kill-STOP test (suspended primary NOT auto-released; `primary_takeover_blocked` emits).
- [ ] Break-glass token: ≥32 bytes; sha256 stored in SQLite; plaintext at `/etc/argus/break-glass.token` mode 0400 owned by root or argus-admin group; never logged.
- [ ] Break-glass rotation (`argus-ctl rotate-break-glass`) invalidates previous hash immediately.
- [ ] `argus-ctl reclaim-session` requires break-glass token; rejects without; audit log records every use.
- [ ] `yield_session` requires primary-auth; `argus-ctl reclaim-session` requires break-glass-auth — auth split structurally enforced.
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **`/exit` send-keys timing:** CC may not immediately exit on `/exit` send-keys; the 10s grace window should be sufficient but a slow-running tool call could push toward it. The graceful → force escalation is the safety net.
- **`#SEND-KEYS` tag drift:** if the Sentinel coexistence contract is mishandled, Sentinel's watcher might re-send `/compact` while Argus is also doing so. The tag invariant is the agreed-upon de-dup signal; document the contract explicitly for the Sentinel team's awareness during the proof window.
- **Break-glass token compromise:** if `/etc/argus/break-glass.token` is exfiltrated, the attacker has admin authority. Compensating controls: file mode 0400 + group ownership; rotation CLI; audit log immutability. No further mitigation in v1; future v2 may add token-source-IP binding or multi-factor.

### Sentinel multi-role retirement cross-reference

Sentinel role 1 (stalled-pattern-detector) retirement gate: Argus v1 ships + ≥1 week stable stalled-detection. This phase delivers the mechanism; the gate is a Conductor + CEO observation call.

### Guidance for Phase H

<guidance>
Workforce Signal A (Stop hook + 30s threshold + zero in-progress TodoWrite tasks → close errand) consumes the lifecycle primitives from this phase: `close_session` for the actual termination; `session_stalled` event for the trigger signal. Workforce TLs do NOT re-implement stall detection or close semantics — they consume.
</guidance>
</core>
</section>
<!-- /conductor-review:D -->

<!-- phase:E -->
<section id="phase-E">
## Phase E: Cross-Session Permissions

<core>
### Objective
Build the router-level cross-session permission enforcement layer — a thin gate sitting in front of every MCP request, hook POST, and plugin tool call that decides who can read/act-on which session based on the agent hierarchy. Permission semantics are CEO-sees-all-transitively, PM-sees-self+descendants+peers, with explicit carve-outs for errand-targeted ops and admin operations.

### TL ownership
- **TL-Permissions** owns the entire phase. No sub-TLs — Phase E is small (~2–3 worker-days, ~500 LOC) and tightly coupled internally; sub-TLs would create more coordination overhead than they save. The TL lead's loaded context is permission semantics, ancestor-walk algorithm, denial reporting + audit log — distinct invariants that belong nowhere else in Argus' codebase.

### Prerequisites
- Phase A complete: daemon, registry, audit log, token issuance + `X-Argus-Token` validation.
- Phase B complete: hook POST endpoint, claimed-session model, registry-bound `X-Argus-Agent-Id` identity.

### Implementation

<mandatory>
- **`parent_agent_id` is INFERRED from the caller's `X-Argus-Agent-Id` header at the router** (Kyle Note #3). The caller does NOT pass `parent_agent_id` as a tool argument. Tool arguments that name `parent_agent_id` are rejected with an explicit error. The registry is the source of truth for parent_id chains; the router walks them.
- **Plugins NEVER have ambient authority.** Every plugin tool call is on behalf of a specific caller via signed/sealed caller context forwarded by the aggregator (Phase F). The aggregator's signing happens in F; the verification happens here in E.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers.**
</mandatory>

**Caller-context extraction.** Every request — MCP tool call, MCP resource fetch, hook POST, plugin-forwarded tool call — arrives with `X-Argus-Token` and `X-Argus-Agent-Id` headers. The router validates `X-Argus-Token` against the registry, confirms the token-to-agent_id binding, and produces a sealed caller-context structure: `{agent_id, role, parent_id_chain, claim_ids, request_ts}`. The caller-context is computed once per request and passed through to permission checks; it is signed by the daemon's HMAC key (loaded at startup from `/etc/argus/hmac.key`) so downstream plugin forwarders cannot tamper or impersonate.

**Permission rules by operation type.** Five rule classes apply:
- **Read ops** (`get_session_state`, `mcp://sessions/{id}/...`, `tail_command`): caller is ancestor of target OR peer of target OR primary.
- **Action ops** (`close_session`, `interrupt_session`, `compact_session`, `run_command`, `yield_session`): caller is ancestor of target OR primary. (Peers cannot act on each other — that's a deliberate guardrail against PM-to-PM forcible interventions.)
- **Errand-targeted ops** (Workforce-dispatched: `kill_errand`, `compact_errand`, `tail_errand_output`): caller is direct parent of target OR primary. Errands are explicitly excluded from peer-read — errand siblings cannot observe each other.
- **Admin / lifecycle-sensitive ops** (`heartbeat`, `yield_session`, primary-yield, `argus-ctl claim-session`): primary-only.
- **Break-glass-admin ops** (`argus-ctl reclaim-session`, `argus-ctl force-release-primary`): break-glass-token-auth only — bypasses the agent-hierarchy entirely.

**Ancestor-walk implementation.** The registry denormalizes `parent_id` per session (set at claim time, persisted in SQLite). The ancestor walk is iterative with a hard depth bound of 10 for cycle safety (no real hierarchy approaches this; the bound exists to fail-fast on misconfigured chains). Walk results are cached per-request (cache key = `(caller_agent_id, target_agent_id)`, lifetime = single request); a cross-request cache is intentionally NOT added in v1 because registry churn from claim/release is frequent enough that staleness risk outweighs lookup-cost savings.

**Resource scoping.** `mcp://sessions` (the list resource) returns sessions visible per the caller's permission set. CEO sees every claimed session transitively (root claim → all descendants). A PM sees its own session, all descendants in the PM's subtree, and any peer claimed sessions (sibling PMs under the same parent CEO, for the read-peer rule). Workers see only self. Plugins see only what the caller-context they're operating on behalf of would see.

**Permission denial reporting.** On denial, the router returns an explicit MCP error code (`PERMISSION_DENIED` with a specific sub-code per rule class) and a clear human-readable message identifying the rule violated (e.g., "PM cannot act on peer PM's session — action ops require ancestor relationship"). Every denial writes an audit log entry with caller-context, target, op, rule violated, timestamp. The audit log is the system's record for security review.

<guidance>
The permission layer is a thin gate, not a policy engine — it implements the rules above as predicates and applies them mechanically. A future v2 may add operator-configurable rules (e.g., custom carve-outs for specific plugins); v1 ships with the static rule set above and no runtime policy customization. This keeps the phase small and the security review surface tight. The HMAC key at `/etc/argus/hmac.key` should be generated at daemon-install time (random ≥32 bytes, mode 0400). Document the key-rotation procedure (regenerate, re-sign in-flight contexts via short overlap window) but defer implementation to v2.
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Downstream / dependent |
|---|---|---|---|
| 4 | `X-Argus-Token` validation everywhere | **Enforcer at router** (A issued and stored; E enforces on every request) | TL-Sessions (B), TL-Plugin-Architecture (F), TL-Workforce (H) |
| 7 | Permission walk uses denormalized `parent_id` | **Defined + enforced here** | TL-Lifecycle (D: break-glass-auth path uses primary-OR-break-glass; not parent walk), TL-Workforce (H: errand parent inference) |

E outputs: `argus/permissions/router_gate.py` (the integration point — every MCP request, hook POST, and plugin-forwarded call passes through this), `argus/permissions/rules.py` (rule predicates), `argus/permissions/ancestor_walk.py`, `argus/permissions/caller_context.py` (sealed-context signing and verification), `argus/permissions/denial.py` (error reporting + audit log writes).

### Expected Outcomes
- Every MCP tool call, MCP resource fetch, and hook POST passes through the router gate; unauthenticated or impersonating requests rejected with explicit error.
- The five rule classes apply correctly across a test matrix of (caller, target, op-type) combinations.
- `parent_agent_id` is NEVER accepted as a tool argument — tools that mention it in their schema fail validation, and rogue payloads naming it are rejected at the router.
- Sealed caller-context is HMAC-signed; tampered contexts forwarded by a misbehaving plugin are detected and rejected.
- Denial events appear in the audit log with all required fields.
- `mcp://sessions` list resource scopes correctly per caller role (CEO sees all; PM sees subtree + peers; Worker sees self).

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. The (caller, target, op-type) rule matrix needs full CI coverage — every cell of the matrix tested explicitly. Cycle-safety bound (depth-10) needs a cycle-injection test. HMAC-tampering test (modify a context bit and confirm rejection) is mandatory CI. Pre-CI verification: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:E -->

<!-- conductor-review:E -->
<section id="conductor-review-E">
## Conductor Review: Post-Phase E

<core>
### Verification Checklist

<mandatory>All checklist items must pass before E is considered complete. E is consumed by F + H + every cross-session interaction; bugs here are security bugs.</mandatory>

- [ ] Every MCP tool call passes through `argus/permissions/router_gate.py`; unauthenticated requests rejected with `PERMISSION_DENIED` plus a specific sub-code.
- [ ] `parent_agent_id` argument is rejected at the router with an explicit error when a caller attempts to pass it (Kyle Note #3 — inferred from header only).
- [ ] Read-op rule: ancestor / peer / primary all allowed; non-ancestor non-peer non-primary denied.
- [ ] Action-op rule: ancestor / primary allowed; peer denied (deliberate guardrail).
- [ ] Errand-op rule: direct-parent / primary allowed; siblings + grandparents denied; peer-read does NOT apply to errands.
- [ ] Admin-op rule: primary-only.
- [ ] Break-glass rule: break-glass-token-auth bypasses agent-hierarchy entirely; audit log records every use.
- [ ] Sealed caller-context is HMAC-signed at the daemon; verification at the router rejects tampered contexts with `PERMISSION_DENIED`.
- [ ] Plugins NEVER have ambient authority — every plugin tool call carries forwarded caller-context and is gated against the FORWARDING CALLER's permissions, not the plugin's.
- [ ] `mcp://sessions` list resource scopes correctly per caller role across a test matrix (CEO sees all; PM sees subtree + peers; Worker sees self).
- [ ] Ancestor walk has hard depth bound 10; cycle test confirms fail-fast.
- [ ] HMAC key file `/etc/argus/hmac.key` is mode 0400 owned by argus-admin or root; never logged.
- [ ] Audit log records every denial with caller-context, target, op, rule violated, timestamp.
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Per-request cache TTL:** the per-request cache assumes the ancestor walk's inputs (registry parent_id chain) are stable for the request duration. If a session is force-released mid-request, the cache could mask the change. Mitigation: registry mutations on a session being walked emit an in-process invalidation event; the cache honors it. Document the invariant explicitly.
- **Plugin caller-context forwarding fidelity:** the aggregator in Phase F is responsible for HMAC-signing and forwarding the caller-context unaltered. A bug there could create an authority-escalation path. Phase F's conductor-review checklist must include a forwarding-fidelity test (plugin call → verify caller-context received at downstream router-gate matches the original).
- **Break-glass-token theft compensation:** since break-glass bypasses everything, token compromise is total compromise. Mitigation (already in D): mode-0400 file ownership, rotation CLI, audit log immutability, no logging of token value. v2 may add token-source-IP binding.

### Guidance for downstream phases

<guidance>
Phase F's aggregator must forward sealed caller-context unaltered (HMAC verifies). Phase H's Workforce dispatch uses the inferred `parent_agent_id` from the caller's header — no tool-argument fallback. Phase G's Hermes consumer does not introduce new permission semantics; existing rules apply to its MCP tools/resources without modification.
</guidance>
</core>
</section>
<!-- /conductor-review:E -->

<!-- phase:F -->
<section id="phase-F">
## Phase F: Plugin Extension Points

<core>
### Objective
Build the six plugin extension categories on top of Phase A's plugin architecture core — the SDK-client-per-plugin aggregator that re-exports plugin MCP tools/resources under the unified daemon surface, the event pub/sub bus, the middleware request/reply chain, tmux session ops, system-integration composition, and hook contribution aggregation. This is the phase that makes Argus an extensible platform rather than a fixed daemon.

### TL ownership
- **TL-Plugin-Architecture / Sub-TL Plugin-Extensions.** Reports up to the same parent TL as A.a2's Plugin-Foundation sub-TL; consumes Plugin-Foundation's manifest schema + control-plane RPC + lifecycle state machine.

### Prerequisites
- Phase A complete: daemon, plugin manifest schema, control-plane RPC, lifecycle state machine, dependency graph.
- Phase B is NOT a hard prerequisite for Phase F itself, but the hook-contribution mechanism here is consumed by B's Hook-Injector at integration time. F and B can run sub-parallel.

### Implementation

<mandatory>
- **Plugin aggregator pattern: SDK-client-per-plugin via `mcp.client.session.ClientSession`. NOT shallow-byte-router.** CEO-approved Phase 2→3. The aggregator opens an MCP client session per plugin sub-process, calls `list_tools` / `list_resources` on each, prefixes tool names as `${plugin_name}_${tool_name}` matching CC's `mcp__<server>__<tool>` convention, and re-exports them on the daemon's primary MCP surface. Calls into prefixed tools route to the correct plugin via the stored client session.
- **Plugins NEVER have ambient authority.** Permission enforcement happens at the aggregator BEFORE forwarding (consumes Phase E's router-gate + sealed caller-context). Forwarded calls carry the verified caller-context HMAC-signed by the daemon.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers.**
</mandatory>

<!-- danger-file: .claude/settings.json shared-with="phase:B,H" -->

**Aggregator architecture.** When a plugin reaches the `healthy` state in the lifecycle state machine, the aggregator opens an MCP client session to it via `mcp.client.session.ClientSession` over the plugin's stdio (or socket — depending on the plugin's manifest). The aggregator calls `list_tools()` and `list_resources()` to discover what the plugin exposes. Each tool name is prefixed with `${plugin_name}_` (matching CC's pre-existing `mcp__<server>__<tool>` naming convention so the orchestration layer's mental model is consistent). Tool calls into prefixed names are dispatched through the stored client session to the originating plugin. Resource URIs are similarly namespaced. Stdio multiplexing safety (from Phase A) ensures clean framing: drain stderr, `PYTHONUNBUFFERED=1`, SDK `stdio_client`. The aggregator handles plugin disappearance — if a plugin transitions out of `healthy`, prefixed tools/resources are removed from the daemon's surface and pending calls are returned with explicit `PLUGIN_UNAVAILABLE` errors. Aggregator integration with Phase E happens at the call-dispatch boundary: every prefixed tool invocation runs through `argus/permissions/router_gate.py` with the caller's sealed context; on permission grant, the aggregator forwards through the client session with the context attached so the plugin can (optionally) honor it for its own internal logic — but the plugin cannot escalate.

**The six extension categories.**

**Category A — Tool/Resource Registration.** Plugins declare tools and resources via their MCP server; the aggregator discovers and re-exports. This is the most commonly used category and the one that produces the user-visible `mcp__<plugin>__<tool>` surface.

**Category B — Lifecycle Event Pub/Sub.** Argus publishes lifecycle events on the control plane (`session_started`, `session_stalled`, `state_diverged`, `primary_lost`, `errand_dispatched`, etc.). Plugins SUBSCRIBE_EVENT for event types they care about and receive EVENT_BROADCAST messages over the control plane. Subscribers are stateless from Argus's perspective — a crash + restart needs to re-subscribe.

**Category C — Middleware Chain.** Plugins can register middleware (`MIDDLEWARE_REGISTER`) that intercepts MCP tool calls before/after dispatch. The chain has stable ordering (manifest `lifecycle.priority` then registration order). Middleware can mutate request/response, short-circuit, or just observe. The middleware contract is request/reply over the control plane (`MIDDLEWARE_INVOKE` / `MIDDLEWARE_REPLY` with timeout); a slow middleware is allowed to block its own chain position but cannot stall siblings — each middleware has an independent timeout.

**Category D — Tmux Session Management.** Plugins can spawn / claim / release tmux sessions via control-plane ops (`CLAIM_SESSION`, `SPAWN_TMUX_SESSION`, `RELEASE_SESSION`). The claimed-session model from Phase B applies; the plugin's manifest declares whether it has session-mgmt authority.

**Category E — System-Integration Composition.** Plugins can declare a system-integration role (e.g., Workforce integrates Hermes + tmux + hooks). System-integration plugins get composition-level scaffolding from the daemon: hook contributions are aggregated, event subscriptions are managed, and tmux session ops are gated. Workforce in v1.5 is the first system-integration plugin.

**Category F — Hook Contributions.** Plugins declare `hook_contributions` in their manifest (consumed from Phase A.a2's schema). The aggregator collects contributions across all `healthy` plugins, sorts by `lifecycle.priority`, and produces an ordered list per CC hook event key. The aggregator hands this list to Phase B's Hook-Injector via an internal control-plane RPC (`HOOK_CONTRIBUTIONS_UPDATED(plugin_id, event_key, entries[])`); the Hook-Injector merges into `.claude/settings.json` using Option B command-path ownership. This is the cross-phase contract that makes plugin-contributed hooks possible.

<guidance>
The six categories are not independent code modules — they're a taxonomy of how plugins compose. Category A is implemented in `argus/plugin/aggregator.py`; B in `argus/plugin/events.py`; C in `argus/plugin/middleware.py`; D in the control-plane RPC handlers from A; E is a composition shape, not a separate file; F in `argus/plugin/hook_contributions.py`. The aggregator's permission-enforcement integration with Phase E is a single hot path — every prefixed tool call. CI must include a permission-bypass test (attempt to call a plugin tool with mismatched caller-context; assert PERMISSION_DENIED).
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Upstream / downstream |
|---|---|---|---|
| 1 | Plugin manifest `hook_contributions` field | **Aggregator consumes; emits HOOK_CONTRIBUTIONS_UPDATED to Hook-Injector (B)** | Schema defined in A.a2; consumed by B; contributed-to by H |
| 2 | SDK-client aggregator API | **Built here** | Manifest + lifecycle in A.a2; consumed by G (Hermes as a v2 plugin migration target) + H (Workforce as first plugin) |
| 4 | `X-Argus-Token` validation everywhere | **Aggregator enforces via E's router-gate** | A issues; E enforces; F integrates at call boundary |
| 6 | `.claude/settings.json` ownership convention | **Aggregator emits hook-contribution intent via control-plane RPC** (not direct write) | Hook-Injector (B) is sole writer |

F outputs: `argus/plugin/aggregator.py`, `argus/plugin/events.py`, `argus/plugin/middleware.py`, `argus/plugin/hook_contributions.py`. Internal control-plane RPC additions: `HOOK_CONTRIBUTIONS_UPDATED`. Cross-phase event from F into B: `hook_contributions_updated(plugin_id, event_key, entries[])`.

### Expected Outcomes
- A stub plugin exposing 2+ MCP tools is registered, healthy, and its tools appear on the daemon's MCP surface as `${plugin_name}_${tool_name}`.
- Tool invocations into prefixed names dispatch correctly to the originating plugin's client session.
- Plugin disappearance (lifecycle transition out of `healthy`) removes prefixed tools/resources within one health-check cycle; pending calls return `PLUGIN_UNAVAILABLE`.
- A stub plugin subscribes to `session_stalled`; receives EVENT_BROADCAST on stalled-event emission.
- A stub middleware plugin observes a tool call's request and response without mutation; chain ordering verified.
- A stub system-integration plugin contributes hooks via `hook_contributions`; the aggregator emits `HOOK_CONTRIBUTIONS_UPDATED` to Phase B's Hook-Injector; entries land in `.claude/settings.json` under Option B path prefix.
- Plugin-call permission enforcement integrates with Phase E's router-gate — bypass attempts denied.

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. The aggregator's permission integration is a security boundary — explicit CI coverage for bypass attempts is mandatory. Stub plugins under `tests/fixtures/plugins/` exercise the six categories. Pre-CI: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:F -->

<!-- conductor-review:F -->
<section id="conductor-review-F">
## Conductor Review: Post-Phase F

<core>
### Verification Checklist

<mandatory>All checklist items must pass before Phase G (Hermes consumer) and Phase H (Workforce as first plugin) can begin. F is the platform-completion gate.</mandatory>

- [ ] Aggregator opens `mcp.client.session.ClientSession` per healthy plugin; tools discovered via `list_tools()` and resources via `list_resources()`.
- [ ] Tool-name prefix `${plugin_name}_${tool_name}` matches CC's `mcp__<server>__<tool>` convention.
- [ ] Aggregator is SDK-client-per-plugin, NOT shallow-byte-router (verify implementation reads as such — sealed Phase 2→3 decision).
- [ ] Plugin disappearance removes prefixed tools/resources within one health-check cycle; pending calls return `PLUGIN_UNAVAILABLE`.
- [ ] Category B: stub plugin subscribes to `session_stalled`; receives EVENT_BROADCAST.
- [ ] Category C: middleware chain ordering by `lifecycle.priority` then registration order; per-middleware timeout enforced.
- [ ] Category D: tmux session ops (CLAIM/SPAWN/RELEASE) work with manifest-declared authority; un-authorized plugin call rejected.
- [ ] Category E: stub system-integration plugin lifecycle works end-to-end.
- [ ] Category F: hook contributions aggregated across plugins; `HOOK_CONTRIBUTIONS_UPDATED` event sent to Hook-Injector (B); entries appear in `.claude/settings.json` under Option B path prefix.
- [ ] Permission integration: every aggregator-dispatched call passes through E's router-gate with sealed caller-context; tampering rejected; bypass-attempt CI test passes.
- [ ] Stdio multiplexing safety (stderr drain, PYTHONUNBUFFERED=1, SDK `stdio_client`) verified — a stub plugin with chatty stderr does not deadlock.
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Aggregator latency:** every prefixed tool call adds a hop (daemon ↔ plugin client session). On a single-machine deployment this is microseconds; on misconfigured deployments with TCP fallback this could grow. Document expected latency envelope and add an aggregator-latency event metric for observability.
- **Hook-contribution merge conflict:** if two plugins contribute hook entries with overlapping `command` paths under Option B's prefix range, the aggregator's `lifecycle.priority` sort is the tie-breaker. Plugins are advised to namespace their script names within the `argus-*.sh` prefix (e.g., `argus-workforce-stop.sh`, `argus-other-stop.sh`) to make conflicts impossible. Document the convention.
- **Forwarded caller-context fidelity:** Phase E's HMAC verification depends on F not mutating the context. CI must include a forwarding-fidelity test.

### Guidance for Phase G and Phase H

<guidance>
Phase G consumes the plugin platform at a minimal level — it does NOT become a plugin in v1 (only in v2). G's TL should pay attention to F's manifest schema and aggregator surface for its v2 plugin-migration design notes. Phase H is the first end-to-end consumer of all six extension categories at v1.5. TL-Workforce should read this section's `Implementation` subsection as required input. Run `/lethe compact` before starting H to release F-debugging context.
</guidance>
</core>
</section>
<!-- /conductor-review:F -->

<!-- phase:G -->
<section id="phase-G">
## Phase G: Hermes Integration v1 (Consumer)

<core>
### Objective
Integrate Argus with the existing Hermes orchestrator as a consumer — subscribe to Hermes' admin socket for message-flow events, expose Hermes inbox state as MCP resources, and rebroadcast events onto Argus' control plane so plugins (specifically Phase H Workforce) can subscribe. v1 Argus does NOT mediate message sending. v1 is consumer + state aggregator only.

### TL ownership
- **TL-Hermes-Integration.** No sub-TLs — Phase G is ~2–4 worker-days and integrationally focused on a single external interface.

### Prerequisites
- Phase A complete: daemon, MCP server, registry, control-plane event bus.
- Phase F complete: aggregator + event pub/sub (Category B) — G's rebroadcast uses F's EVENT_BROADCAST mechanism.
- Hermes daemon running with admin socket at `ipc:///run/orchestrator/admin.ipc` (external prerequisite; verified at integration time).

### Implementation

<mandatory>
- **v1 Argus is a CONSUMER, not a mediator.** `send_message` remains a Hermes-native MCP tool on the per-session Hermes sidecar. Argus does NOT proxy, queue, or filter outgoing messages in v1. Migration to v2 (Hermes-as-plugin) is gated on separate Hermes simplification and is out of scope here.
- **No Hermes rewrite.** G consumes the existing admin socket's wire format. If a wire-format change is needed for v2, that's a Hermes-side change, not Argus's.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers.**
- **Forward-looking v2 design notes are mandatory deliverables, not stretch.** The v1 control-plane RPC schema must NOT close doors that v2's Hermes-as-plugin migration would need — the TL produces a 1-pager memo confirming this.
</mandatory>

**Admin socket consumer.** A ZMQ client connects to `ipc:///run/orchestrator/admin.ipc` (the existing Hermes orchestrator admin socket) using Hermes's established wire format. Argus subscribes to four event types: `MESSAGE_SENT(msg_id, target, sender, at)`, `MESSAGE_READ(msg_id, read_at)`, `AGENT_REGISTERED(agent_id, role, parent_id, at)`, `AGENT_UNREGISTERED(agent_id, at)`. The client runs in a dedicated asyncio task; reconnection-with-backoff handles transient orchestrator-daemon disruptions (1s → 2s → 4s, cap 30s; never give up). On reconnect, Argus does NOT replay missed events — Hermes's admin socket is a live event stream; missed events show up as inbox-state-correction work via the next periodic reconciliation pull.

**Hermes inbox state as MCP resource.** `mcp://sessions/{agent_id}/inbox` exposes per-session inbox state with fields `{unread: int, last_sent_at: timestamp|null, last_read_at: timestamp|null, recent_msg_ids: list<string>}` per design D19. The state is maintained by aggregating MESSAGE_SENT / MESSAGE_READ events per agent_id (target for sent, originator for read-receipts). The resource is permission-gated through Phase E's router-gate per the standard ancestor/peer/primary read rules.

**Periodic reconciliation pull.** Every 60 seconds (configurable), Argus issues a snapshot read against Hermes's admin socket (`INBOX_STATE_SNAPSHOT(agent_id?)` — exact RPC name TBD by Hermes's existing API surface) to reconcile any drift between Argus's aggregated state and Hermes's authoritative state. Drift > 0 emits `hermes_state_drift_detected` for supervisor review. This is the safety net against missed events on reconnect.

**Event rebroadcast onto Argus control plane.** Each consumed Hermes event is translated into an Argus control-plane event (`hermes.message_sent`, `hermes.message_read`, `hermes.agent_registered`, `hermes.agent_unregistered`) and broadcast via Phase F's EVENT_BROADCAST. Plugins subscribe through the standard Category B event-pub/sub mechanism. Phase H's Workforce subscribes specifically to `hermes.message_sent` filtered for `sender=errand + recipient=parent + content =~ /^complete:/` as its Signal B close-on-idle trigger.

**v2 plugin migration design notes.** The TL produces a 1-pager memo at `docs/plans/designs/v2-hermes-as-plugin-migration.md` covering: which v1 RPC fields the v2 Hermes plugin manifest will need (e.g., `hook_contributions` declarations for Hermes's send-keys L0 mechanism if not yet retired by then); how the existing orchestrator-daemon retirement path works (orchestrator binary deprecation; per-session sidecar deprecation); the compatibility constraint that v1 control-plane RPC must NOT introduce decisions that block v2's plugin-shaped Hermes. This is a design memo, not implementation — but it's a required Phase G deliverable so that v2 migration is not a costly schema-rewrite later.

<guidance>
The reconciliation pull's exact RPC name and signature depend on Hermes's existing admin-socket API. The TL should coordinate with PM-Hermes (via PM-Argus / CEO routing) to confirm the snapshot RPC exists or, if not, scope a tiny Hermes-side addition for it. If a Hermes-side addition is required, treat it as a cross-project dependency and route through CEO before committing to the schedule.
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Downstream |
|---|---|---|---|
| 5 | Hermes admin socket event consumption | **Owned here** | TL-Workforce (H: Signal B close-on-idle consumes `hermes.message_sent`) |

G outputs: `argus/hermes/admin_socket_client.py`, `argus/hermes/inbox_state.py`, `argus/hermes/event_rebroadcast.py`, `argus/hermes/reconciliation.py`. New MCP resource: `mcp://sessions/{agent_id}/inbox`. New events: `hermes.message_sent`, `hermes.message_read`, `hermes.agent_registered`, `hermes.agent_unregistered`, `hermes_state_drift_detected`, `hermes_admin_socket_disconnected`, `hermes_admin_socket_reconnected`. Required deliverable doc: `docs/plans/designs/v2-hermes-as-plugin-migration.md`.

### Expected Outcomes
- Argus connects to Hermes admin socket; subscribes to four event types; receives events live.
- `mcp://sessions/{agent_id}/inbox` returns correct state for a test session that has sent/received Hermes messages.
- Permission rules (Phase E) apply to the inbox resource — caller without read-rights on target denied.
- Event rebroadcast verified: a stub plugin subscribing to `hermes.message_sent` receives broadcasts on Hermes events.
- Reconciliation pull detects injected drift; `hermes_state_drift_detected` emits.
- Reconnect-with-backoff verified by killing the orchestrator daemon mid-connection; Argus reconnects without manual intervention.
- v2 migration memo exists and is reviewable.

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. A test-fixture orchestrator daemon (or admin-socket mock) replays event streams; assert Argus's inbox state matches expectations. Reconnect-with-backoff timing verified via deterministic clock injection. Pre-CI: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:G -->

<!-- conductor-review:G -->
<section id="conductor-review-G">
## Conductor Review: Post-Phase G

<core>
### Verification Checklist

<mandatory>All checklist items must pass before Phase H. H consumes G's `hermes.message_sent` event for Signal B close-on-idle.</mandatory>

- [ ] Admin socket consumer connects to `ipc:///run/orchestrator/admin.ipc` and receives the four event types live.
- [ ] `mcp://sessions/{agent_id}/inbox` returns `{unread, last_sent_at, last_read_at, recent_msg_ids}` per D19.
- [ ] Inbox resource permission-gated per E's rules (read = ancestor / peer / primary).
- [ ] Event rebroadcast onto Argus control plane: stub plugin receives `hermes.message_sent` broadcasts.
- [ ] Reconciliation pull every 60s (configurable); `hermes_state_drift_detected` emits on injected drift.
- [ ] Reconnect-with-backoff: 1s → 2s → 4s, cap 30s; never gives up. Verified by killing orchestrator daemon and observing reconnect.
- [ ] No `send_message` mediation by Argus — v1 consumer-only invariant structurally enforced (no outgoing-Hermes paths in F's code review surface).
- [ ] v2 migration design memo exists at `docs/plans/designs/v2-hermes-as-plugin-migration.md` and is reviewable.
- [ ] v1 control-plane RPC schema does NOT introduce decisions that block v2 Hermes-as-plugin migration (per memo review).
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Hermes admin socket schema drift:** if Hermes's wire format changes between Argus v1 dev and ship, G's consumer breaks. Mitigation: PM-Argus coordinates with PM-Hermes (via CEO) on schema-freeze-during-Argus-build agreement. Document the dependency explicitly.
- **Missed-events on reconnect:** Argus does NOT replay missed events; reconciliation pull is the only correction path. A 60s drift window is acceptable for state aggregation but NOT acceptable for Workforce's Signal B trigger — that requires live events. Document this gap: during a reconnect, Workforce may not auto-close via Signal B; Signal A (Stop-hook + threshold) is the safety net.
- **Reconciliation RPC dependency:** if Hermes's existing admin socket does not expose a snapshot RPC, a Hermes-side addition is required. This is the most likely cross-project schedule risk in Phase G.

### Sentinel multi-role retirement cross-reference

Sentinel role 2 (`#SEND-KEYS` force-send delivery watcher) retirement gate: Hermes wake-pump v5 §11 7-day battle-test criteria. This phase does NOT directly retire Sentinel role 2 — the wake-pump v5 mechanism is owned by Hermes. G consumes Hermes events but does not change Sentinel's role.

### Guidance for Phase H

<guidance>
Workforce's Signal B close-on-idle subscribes to `hermes.message_sent` filtered for `sender=errand + recipient=parent + content =~ /^complete:/`. The event filter logic lives in H, not here — G publishes broadcasts; H filters. Run `/lethe compact` before starting H to release G-debugging context.
</guidance>
</core>
</section>
<!-- /conductor-review:G -->

<!-- phase:H -->
<section id="phase-H">
## Phase H: Workforce / Errand Plugin (v1.5)

<core>
### Objective
Ship the first Argus plugin: Workforce, which provides the `dispatch_errand` MCP tool and supporting infrastructure to replace Claude Code's Agent tool before Anthropic's per-token API billing transition (~2026-06-13). Workforce spawns full CC sessions in per-parent hidden tmux sessions with three-layer instruction injection (universal template + Launch Context + user prompt) and dual close-on-idle (Stop-hook threshold + Hermes completion message). v1.5 ships ON TOP of the v1 plugin platform — Workforce is the first end-to-end consumer of all six extension categories.

### TL ownership
- **TL-Workforce** owns the parent surface (Python plugin implementation), with sub-TL:
  - **Sub-TL Errand-Instructions** — authors `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` as a UNIVERSAL template (prose deliverable, ~150–300 lines of operational doctrine).

### Prerequisites
- Phase F complete: aggregator + six extension categories + hook contributions + permission integration.
- Phase G complete: Hermes admin-socket consumer + event rebroadcast on Argus control plane (specifically `hermes.message_sent` for Signal B).
- v1 daemon + plugin platform stable enough to host a system-integration plugin. (Realistically: Phase A + B + E + F + G all green per their conductor-reviews.)

### Implementation

<mandatory>
- **`dependencies.required = ["hermes"]`** in Workforce's plugin manifest (Kyle Note #5: HARD Hermes dep). Signal B close-on-idle uses Hermes events; without Hermes available, Workforce refuses to start (lifecycle state machine blocks at `pending` → `failed_backoff` until Hermes-consumer is healthy).
- **Three-layer instruction injection** (Kyle Note #2). The three layers are NOT to be conflated:
  - **Layer 1: Universal template via `@<abs-path>`.** `@/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` injected into the spawned errand's launch prompt. Documented Anthropic CC behavior — cite `https://code.claude.com/docs/en/memory`.
  - **Layer 2: Per-dispatch Launch Context block.** `=== ARGUS LAUNCH CONTEXT ===` marker followed by `parent_agent_id`, `errand_id`, `dispatched_at`, then end-marker. This is the per-dispatch data Layer 1 references but does NOT carry.
  - **Layer 3: User prompt.** The original `prompt` argument from `dispatch_errand(prompt, extra_args?)`.
- **`parent_agent_id` is INFERRED from the caller's `X-Argus-Agent-Id` header** (Kyle Note #3). The dispatch tool's argument list does NOT include `parent_agent_id` — passing it as an argument fails validation at the router-gate (Phase E).
- **Crew / Crewmate (v2) are PERSISTENT — no auto-close** (Kyle Note #4). Workforce v1.5 ships ONLY the Errand variant (transient close-on-idle worker). Crew (persistent specialist) and Crewmate (persistent worker) are v2 carry-forward design notes only — NOT shipped in v1.5. Their persistence invariants are recorded here so v2 designers do not accidentally inherit Errand's close-on-idle semantics.
- **Strategy 1 doctrine applies.** No pytest in worker scope; CI-only.
- **Sonnet workers** for Workforce implementation; Opus for sub-TL Errand-Instructions doctrine authoring.
</mandatory>

<!-- danger-file: .claude/settings.json shared-with="phase:B,F" -->

**Plugin manifest.** Workforce's `argus-plugin.toml` declares: `name = "workforce"`, `capabilities.tools = ["dispatch_errand", "kill_errand", "compact_errand"]`, `capabilities.resources = ["mcp://errands", "mcp://errands/{id}", "mcp://errands/{id}/output"]`, `events_subscribed = ["hermes.message_sent", "session_stalled", "session_closed"]`, `events_published = ["errand_dispatched", "errand_completed", "errand_failed", "errand_auto_closed"]`, `required_relationship = "ancestor_of_target | primary"`, `hook_contributions.user_prompt_submit_first_fire = "errand-instruction-injector"`, `dependencies.required = ["hermes"]`. The hook-contribution is the mechanism by which Layer 1's `@<abs-path>` reference enters the spawned errand's first user-prompt-submit cycle.

**Dispatch flow.** `dispatch_errand(prompt, extra_args?)` arrives at the daemon's MCP surface via the aggregator from F. The router-gate (E) extracts the caller's `X-Argus-Agent-Id`, validates against `X-Argus-Token`, infers `parent_agent_id` from the validated identity, and forwards into Workforce with the sealed caller-context. Workforce determines the parent's hidden errand-tmux session (`<parent_agent_id>-errands`) — if it does not exist, Workforce spawns it via Category D's `SPAWN_TMUX_SESSION` and auto-claims it. The session stays claimed for the parent's lifetime. Workforce then spawns a new CC pane inside this session with: the launch script (which Argus owns and configures with `${ARGUS_SESSION_TOKEN}` etc.), a launch prompt that emits the three-layer injection (Layer 1: `@<abs-path>`; Layer 2: Launch Context block with `parent_agent_id`, `errand_id`, `dispatched_at`; Layer 3: the user's `prompt`), and any `extra_args` flags. The errand's `errand_id` is a fresh UUID; Workforce registers the errand in its plugin-local SQLite tables (or Argus core SQLite via a namespaced section) with status `active`.

**Dual close-on-idle.** Two signals can trigger errand close, whichever fires first:
- **Signal A: Stop-hook + 30s threshold + zero in-progress TodoWrite tasks.** Workforce subscribes to `session_stalled` filtered for sessions in its registered-errand list with role=Errand. The 30s threshold (configurable per-errand, default 30s) is shorter than the system-wide 60s default for PM/TL/Worker — errands are expected to complete quickly. On trigger, Workforce calls `close_session(errand_id)` via Phase D's mechanism.
- **Signal B: Hermes `MESSAGE_SENT` event filtered for `sender == errand_agent_id AND recipient == parent_agent_id AND content =~ /^complete:/`.** Workforce subscribes to `hermes.message_sent` from Phase G; on a matching message, immediately calls `close_session(errand_id, force=false)` for the graceful path. The `complete:` prefix is doctrine-prescribed in the errand-instructions.md template (Sub-TL Errand-Instructions deliverable).

The first signal to fire wins; both emit `errand_completed` (Signal B) or `errand_auto_closed` (Signal A) events. If `close_session` fails or errand crashes mid-close, `errand_failed` emits with the failure mode recorded.

**Retention buckets.** Per design D17: `active = indefinite while running` (no expiry); `completed = 4 hours after close`; `failed = 15 days after close`. The Workforce plugin's retention sweeper runs hourly, deleting expired errand records (registry + autopsy snapshots if any). Audit log entries are kept indefinitely per system-wide audit retention.

**Sub-TL Errand-Instructions: the universal template.** This sub-TL is a prose deliverable, NOT implementation. It authors `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md` as a UNIVERSAL template (not per-dispatch customized) that an errand session reads via the Layer 1 `@<abs-path>` mechanism. The template references the Layer 2 Launch Context block to retrieve per-dispatch data (`parent_agent_id`, `errand_id`, `dispatched_at`). The template prescribes: the errand's single-task workload contract (one focused task, then complete); the `complete: <summary>` Hermes reply pattern (this is the Signal B trigger; the errand sends `mcp__hermes__send_message(target=<parent>, message="complete: <summary>")` on done); explicit prohibition of sub-errand spawning (errands MUST NOT call `dispatch_errand` themselves — workforce-tree depth = 1); explicit prohibition of extended user back-and-forth (an errand is single-shot — if it needs clarification it completes with `complete: BLOCKED — <reason>` rather than waiting on user input).

**Crew / Crewmate v2 carry-forward note.** Crew (persistent specialist with always-on tmux pane + persistent state) and Crewmate (persistent worker) are NOT shipped in v1.5. The design notes for them live in the Argus design doc 2026-05-16 Topic 8. v2 designers must remember: **Crew/Crewmate are PERSISTENT — they exit ONLY via explicit tool call (`kill_crewmate`, `dismiss_crew`) or via parent exit cascade — NEVER via close-on-idle.** Errand's Signal A and Signal B logic must NOT be inherited by Crew/Crewmate when v2 designs them.

<guidance>
Workforce's plugin-local SQLite tables (or Argus core SQLite namespaced section — TL choice) need a tiny schema: `errands(errand_id, parent_id, dispatched_at, status, completed_at, signal_used, autopsy_path)`. The retention sweeper queries by `status + completed_at + (now - retention_window)`. Sub-TL Errand-Instructions should produce a first draft of the template early in the phase so TL-Workforce can validate the three-layer injection against actual prose. The two sub-deliverables converge at the integration test: dispatch a real errand → confirm Layer 1+2+3 received → confirm errand executes → confirm `complete:` send → confirm Signal B close.
</guidance>

### Integration Points
Per TL split proposal §5:

| # | Integration surface | This phase's role | Upstream |
|---|---|---|---|
| 1 | Plugin manifest `hook_contributions` | **Workforce contributes** `user_prompt_submit_first_fire = "errand-instruction-injector"` | A.a2 (schema), F (aggregator emits to B), B (Hook-Injector writes settings.json) |
| 2 | SDK-client aggregator API | **Workforce is consumed by the aggregator** as a Category E system-integration plugin | A.a2 (lifecycle), F (aggregator) |
| 5 | Hermes admin socket event consumption | **Workforce subscribes** to `hermes.message_sent` for Signal B | G (consumer + rebroadcast) |
| 7 | Permission walk uses denormalized `parent_id` | **Errand-targeted ops** (`kill_errand`, `compact_errand`) consume the parent-only rule | E (router-gate + ancestor walk) |
| 8 | Three-layer instruction injection contract | **Owned here** (Layer 1 reference contributed to Hook-Injector via aggregator) | B (Hook-Injector aggregates Layer 1 reference into settings.json) |

H outputs: `plugins/workforce/argus-plugin.toml` manifest, `plugins/workforce/main.py`, `plugins/workforce/dispatch.py`, `plugins/workforce/signals.py` (Signal A + Signal B logic), `plugins/workforce/retention.py`, `plugins/workforce/instructions_injector.py` (the hook contribution implementation). Sub-TL prose deliverable: `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md`. v2 design memo: `docs/plans/designs/v2-crew-crewmate-persistence-notes.md`.

### Expected Outcomes
- Workforce plugin manifest validates; plugin reaches `healthy` in the lifecycle state machine; aggregator exposes `workforce_dispatch_errand` etc. on daemon MCP surface.
- `dispatch_errand(prompt)` from a test caller produces a running errand in `<caller>-errands` hidden tmux session; three-layer injection visible in the errand's pane scroll.
- Signal A close fires after a test errand stops + 30s idle + zero in-progress tasks; `errand_auto_closed` event emits.
- Signal B close fires when a test errand sends Hermes `complete: <summary>` to its parent; `errand_completed` event emits.
- Permission rules: caller without ancestor-of-target rights cannot `kill_errand`; sibling errands cannot observe each other (errand-op rule).
- `dependencies.required = ["hermes"]` enforced: if Hermes admin-socket consumer (Phase G) is unhealthy, Workforce blocks at `pending` → `failed_backoff` and does NOT start.
- Universal template `errand-instructions.md` exists, references Launch Context block correctly, prescribes `complete:` doctrine, prohibits sub-errand spawning + extended back-and-forth.
- v2 Crew/Crewmate carry-forward memo exists.
- Retention sweep deletes a completed-errand record after 4h (verified via clock injection in CI).

### Testing Recommendations
Per Strategy 1 doctrine: CI-only. End-to-end CI fixture: orchestrator daemon + Hermes daemon mock + Argus daemon + Workforce plugin + test errand. Dispatch → Layer 1+2+3 injection → errand sends `complete:` → Signal B closes. Signal A: stub Stop event + 30s clock injection → close. Permission negative tests: cross-caller `kill_errand` denied. Retention: clock injection past 4h boundary → record deleted. Pre-CI: `ruff check` + `pyright` + `git diff --cached --stat`.
</core>
</section>
<!-- /phase:H -->

<!-- conductor-review:H -->
<section id="conductor-review-H">
## Conductor Review: Post-Phase H

<core>
### Verification Checklist

<mandatory>All checklist items must pass before v1.5 is considered ready for Anthropic-deadline cutover. This is the final v1.5 gate.</mandatory>

- [ ] Workforce plugin manifest validates per A.a2's Pydantic schema; lifecycle reaches `healthy`.
- [ ] `dependencies.required = ["hermes"]` enforced: Workforce blocks at `pending` → `failed_backoff` if Hermes-consumer (G) is unhealthy.
- [ ] `dispatch_errand(prompt)` produces a running CC errand in `<caller_agent_id>-errands` hidden tmux session.
- [ ] `parent_agent_id` is inferred from caller header (NOT tool argument) — attempts to pass as argument fail at router-gate.
- [ ] Three-layer injection verified in errand's pane scroll: Layer 1 `@<abs-path>` reference resolves to `/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md`; Layer 2 `=== ARGUS LAUNCH CONTEXT ===` block carries `parent_agent_id` + `errand_id` + `dispatched_at`; Layer 3 user `prompt` follows.
- [ ] Signal A (Stop-hook + 30s + zero-in-progress) closes a test errand; `errand_auto_closed` event emits.
- [ ] Signal B (Hermes `MESSAGE_SENT` filtered for `sender==errand AND recipient==parent AND content =~ /^complete:/`) closes a test errand; `errand_completed` event emits.
- [ ] First-to-fire-wins between Signal A and Signal B verified.
- [ ] Permission rules: sibling errand cannot `kill_errand` peer; non-ancestor caller denied; grandparent denied (errand-op = direct parent or primary only).
- [ ] Universal template `errand-instructions.md` exists at the documented path; references Launch Context block; prescribes `complete: <summary>` doctrine; explicitly prohibits sub-errand spawning + extended back-and-forth.
- [ ] Cite `https://code.claude.com/docs/en/memory` present in the template (or in `dispatch.py` comment near the `@<abs-path>` construction) as documentation of CC's memory-include behavior.
- [ ] v2 Crew/Crewmate carry-forward memo exists; explicitly notes Crew/Crewmate are PERSISTENT — no auto-close.
- [ ] Retention sweep: completed-errand record deleted after 4h (clock-injected CI test); failed-errand record deleted after 15d (clock-injected CI test).
- [ ] CI green: `ruff check` clean; `pyright` clean.

### Known Risks

- **Anthropic deadline pressure:** v1.5 must ship by ~2026-06-13 (Day 27 from plan date). If v1 critical path A → F → G slips, Phase H starts late. The v1.5 standalone-fallback (Option B, documented in Phase Summary) is the CEO-driven scope-compression contingency; trigger date is 2026-05-29 (Day 12).
- **`@<abs-path>` behavior drift:** Anthropic CC's `@<abs-path>` memory-include is documented (cited above) but undocumented behavior changes could regress it. Mitigation: TL-Workforce dispatches a smoke-test errand in CI on every change, verifying Layer 1 resolution works on the pinned CC version.
- **Errand recursion bug surface:** if the doctrine prohibition against sub-errand spawning is honored only by prose (template instruction), a misbehaving errand model could attempt recursion. Belt-and-suspenders: Workforce's `dispatch_errand` checks the caller's role at the router-gate; role=Errand callers are denied with `ERRAND_RECURSION_DENIED`. Implement this as a hard guardrail, not just a soft instruction.
- **Signal B false-positive on `complete:` substring:** if an errand's regular output happens to start with `complete:` for innocent reasons (e.g., reporting a file-name like `complete: README.md` in the message body), Signal B fires spuriously. Mitigation: the doctrine reserves the `complete:` prefix exclusively for completion; the template author makes this explicit. v2 may add a stricter marker (e.g., `=== ARGUS COMPLETE ===` block) but v1.5 uses the simpler prefix per design D-Workforce.

### Final v1.5 ship gate

After this review passes, Argus v1 + v1.5 are ready for production cutover. The Anthropic deadline (~2026-06-13) is the cutover trigger; PM-Argus + CEO + Kyle coordinate the actual cutover steps (orchestrator dispatch routing change from CC Agent tool → Workforce). The cutover is a CEO-led operation, not part of the Argus plan.

<guidance>
Post-cutover monitoring: observe `errand_completed` vs `errand_auto_closed` vs `errand_failed` event ratios for the first week. A high `errand_failed` rate suggests doctrine issues in the template or signal-B regex too narrow; the sub-TL Errand-Instructions revisits the template. A high `errand_auto_closed` rate (vs `errand_completed`) suggests errands are not sending `complete:` reliably; investigate doctrine reinforcement. The first-week observation also informs Sentinel role 1 retirement decision (stalled-pattern-detector → retire after ≥1 week stable in production).
</guidance>
</core>
</section>
<!-- /conductor-review:H -->
