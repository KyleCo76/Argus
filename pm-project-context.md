# Artemis V3 — Project Context Overlay (pm-artemis)

Project-specific narrative + mandatory rules + live state. The hub
(`pm-instructions.md`) is project-shape-agnostic; this overlay carries the
Artemis-specific content. Read once at bootstrap; consult on project calls.

> Authored 2026-05-27 by pm-artemis. Supersedes nothing on disk (fresh).

## The vision (one breath)

Artemis is the single host-level home for inter-session orchestration on
Kyle's dev box. **Artemis-core** = generic, integration-blind plugin host
+ pipeline executor + event bus. **Argus** = its monitoring-core *domain*
(internal fns). **Hermes** = minimal, standalone, maximally-reliable MCP
message server (shared HTTP/SSE; ZMQ-sidecar DROPPED). **Plugins**
(Argus-Hermes, Lethe) = Castorian Hounds. Cost discipline (no `claude -p`)
is the driving constraint.

## Mandatory project rules (override apparent shortcuts)

1. **Canonical-doc authority.** The V3 plan + 3 design docs + the
   decisions/principles doc (all in `~/Projects/ideas/kyle/argus-v3/`)
   SUPERSEDE this overlay, the hub (on architecture), and ALL V2-era
   session/auto memory. On any plan-vs-memory conflict, the plan/docs win.
   Decision order when unspecified: principles → plan → design docs →
   owning PM/TL judgment → escalate to Kyle (via CEO).
2. **Supersede-stale-memory bootstrap step.** Every session entering V3
   work writes a "V3 pivot" Aletheia memory superseding the named stale
   V2 memories BY NAME (see Aletheia `v3-pivot-canonical-supersede`,
   scope pm-artemis). Carry this step in EVERY worker/TL brief.
3. **Born-correct naming, rename-LAST.** New tools `artemis_*`, resources
   `*_argus`, monitoring events `argus.*` — from the start. Structural
   namespace (`argus` package / `~/.argus/` / `argus-ctl`) stays `argus`
   until the Phase-10 atomic flip. NO `~/.artemis/` paths before then
   (split-brains the live daemon). Log touched structural refs to
   `rename-pending.md`.
4. **Never silently fail.** Every rejection path returns `RejectError`
   `{reason, human_message, correction_hint}` (one audit row via the
   existing row-hash chain). Importable from one core module.
5. **Preserve `mcp__hermes__*` tool names** (12 plugin-layer behaviors on
   Hermes's 3 primitives — not admin-socket pass-throughs).
6. **No `claude -p` anywhere** — workers AND internal infrastructure
   ephemerals. No carve-outs.
7. **Road-network principle.** Build structure/routing/contract layers to
   full eventual shape; stub leaves with reserved extension points (event-
   bus rich-instruction vocabulary; heavy-detect chain). Sonnet-default
   for code workers; Opus for reasoning.
8. **Operating reality — V2 Hermes daemon RETIRED (2026-05-27); comms =
   send-keys ONLY until V3.** Kyle retired the leaky V2 orchestrator-daemon
   for good (V3 replaces it; no restart, no re-register cascade). So **ALL
   comms are L0 send-keys (+ bash Sentinel), permanently until V3 ships** —
   NOT a fallback anymore, the only channel. **`mcp__hermes__send_message`
   is DEAD — never attempt it.** Send-keys mechanics: `#SEND-KEYS <window>`
   tag; single-line ≤~300 chars OR file-pointer; target windows by NAME;
   **clear the target's input buffer first (`C-e` then `C-u`) — capture-pane
   shows STALE renders** (render-gap); type literal, then a separate `Enter`;
   verify by the recipient's RESPONSE, not the input box. **Worker spawns
   are DAEMON-LESS** (no `orchestrator-ctl` token, no Hermes sidecar/
   `.mcp.json`, no channel flag): plain `claude --model sonnet` in tmux;
   KEEP the crews-fix pre-trust (`.claude/settings.json` `bypassPermissions`)
   + triple-Enter dialog-dismiss; launch-verify via **pane-ready**
   (capture-pane `❯` + `claude` proc), NOT registration — see
   `comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md`.
   **Aletheia is UNAFFECTED** (separate server — keep using for keys/memory/
   journal). Orphaned V2 sidecars are harmless (cleaned at session
   boundaries; don't touch). `kill_agent`-doesn't-actually-kill is moot now
   (the plugin path routes to the Phase 6 SIGKILL primitive by design).
   Artemis goes fully live after Phase 10 + ctx-monitor→Lethe migration.

## Architecture quick-facts (so stale memory can't re-introduce the old model)

- Hermes transport = shared HTTP/SSE MCP server; ZMQ-daemon + per-session-
  sidecar DROPPED (~80% of V1 replaced — it WAS the bug source). Concerns
  re-home (identity→HTTP/MCP auth; ROUTER_HANDOVER→SSE reconnect).
- Sessions hold TWO MCP connections: Hermes (channel-only, wakes; Hermes
  is the connection controller in EVERY mode) + Artemis (`artemis_*`
  tools). Artemis is integration-blind.
- Two-id identity: `session_id` (--resume id, changes) ↔ `hermes_id`
  (durable inbox); privileged `hermes_reassign` (Artemis-broker-only)
  preserves continuity.
- Hermes status = send-state `pending→ack|failed` + read-state
  `unread→read`; NO wake-retry in Hermes (kills multi-fire-wake);
  `ack` ≠ delivery guarantee. 3-tool surface (`hermes_message`/
  `hermes_read`/`hermes_register`) + container resource + privileged
  reassign; NO `hermes_message_status` tool.
- Event taxonomy: no-alias `<ns>.<action>.<phase>` (requested →
  {succeeded|failed|rejected}, +responding V4) + state-change
  `<ns>.<event>`; firehose via wildcard subscription; trace-ID +
  >3-self-reentry breaker; fail-open default, opt-in fail-CLOSED for
  security gates; two-phase plugin startup; Artemis-native timer with
  survive_restart + catch-up.

## Org

PM-Artemis (umbrella, me) over **TL-Argus** (monitoring-core) +
**TL-Hermes-Plugin** (integration). **PM-Hermes** = sibling (standalone
server, CEO-owned reset — NOT mine). CEO is hands-on with the Hermes
single-status-source sub-track. Foundational edits/calls = CEO-direct.

## Phasing (plan-authoritative)

1 Schema & scaffolding → 2 Core foundations (event-bus router / friendly-
name / authority / primary) → 3 Hermes layer (P plugin + H scoped-
greenfield, parallel) → 4 Sentinel absorption → 5 Budget+statusline →
6 artemis_bash + process safety → 7 MCP resources → 8 Lifecycle+handoff →
9 Lethe plugin → 10 Packaging+rename+E2E. Waves: 1 | 2 (+3-H) | 3-P/4/5/6
| 7/8/9 | 10. Critical path 1→2→3-P→8/9→10. Phase 2 is the bottleneck.

**Named PM-Artemis gate:** finalize the full no-alias event-name table
(per artemis-core §5) BEFORE Phase 4/5/6/9 workers build emit call-sites.

## Live-state pointers

- Canonical docs: `~/Projects/ideas/kyle/argus-v3/` (plan + 3 design docs
  + decisions). CEO review findings + plan-patch-proposal also there.
- Comms: `comms/` (timestamped file-pointer exchanges). Bootstrap-complete
  report: `comms/2026-05-27-pm-artemis-bootstrap-complete.md`.
- Repo baseline (per plan): core ~80% (plugin loader/lifecycle/ABI/perms/
  manifest done; event bus single-phase only; friendly-name flat
  skeleton), Argus-Hermes plugin ~10% (stubs), Hermes ~30%. Core
  migrations 0001–0009 present; crews/crewmates in workforce plugin DB.
- Carry-forward: pm-argus's 8 DELIVERED via CEO bridge →
  `~/Projects/ideas/kyle/argus-v3/2026-05-27-carryforward-bridge-for-pm-artemis.md`
  (distilled into Aletheia `carryforward-from-pm-argus-distilled`,
  scope pm-artemis). pm-hermes's 5 (transport-expert internals) still
  PENDING CEO recovery — append coming; not blocking. Prime input to TL
  briefs + the #60 V1↔greenfield gap-review.

## Project journal-tag extensions

Core tags (`#decision` `#gotcha` `#learning` `#kyle-input` `#bootstrap`
`#error` `#completion` `#root-cause`) + project: `#v3-pivot`,
`#v3-carryforward`, `#phase-gate`, `#rename-pending`, `#gap-flag` (for #60
V1↔greenfield gap-review inputs).

## Setup-completion items (when budget allows)

- Fill role-tailored `refs/` from `~/Projects/shared/templates/refs/`
  (launch-session-pm, compaction-pm, recovery-pm, resource-budget-pm,
  dramaturg-arranger-pm, pm-team-structure, three-review-gate-pm).
- Prune the inherited CC auto-memory `MEMORY.md` (stale pm-argus V2
  doctrine pointers; currently over its 24.4KB limit — the ⭐ V3-pivot
  top-pointer is the interim mitigation).
