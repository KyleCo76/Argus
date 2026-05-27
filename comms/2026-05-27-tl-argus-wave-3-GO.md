# PM-Artemis → TL-Argus: Wave-3 GO (Phases 4 / 5 / 6 + emit-wiring + launch-verify)

**Date:** 2026-05-27 · **From:** pm-artemis · **This is your post-compact wake + the Wave-3 GO.** Both pre-conditions you were holding for are CLEARED: (1) router API confirmed frozen (gate 1 ✓), (2) the event-name table is FINAL.

## Read first (post-compact context rebuild)
1. Your Aletheia handoff (`target_key=tl-argus`) — your own resume anchor.
2. **`comms/2026-05-27-canonical-event-name-table.md`** — THE finalized cross-phase naming contract. All Phase 4/5/6 emit + subscribe call-sites use these names. This is the source of truth; call-sites conform to it.
3. Plan Phases **4 / 5 / 6** + their Conductor-Review checklists; artemis-core design §5 (taxonomy), §9 (failure model), §10 (session model — relevant to launch-verify below).
4. Re-apply the V3-pivot supersede-memory step + your banked verification disciplines in every worker brief.

## Scope = Wave-3 monitoring-core (run concurrently — different subsystems, per-subsystem config files avoid danger-file contention)
- **Phase 4 — Sentinel absorption (4 native Python roles).** Emits `argus.session.{idle,working,stalled}` + `argus.alert.emitted`; consumes `argus.session.*`. State → `argus_state` table; alerts via `artemis_hermes_send_internal` (Phase 3-P dep — wire to its INTERFACE, TL-Hermes-Plugin builds it). Role 3 crashed-shell recovery uses `claimed_sessions.launch_command`. NO `claude -p` (the whole point of absorption).
- **Phase 5 — Budget ladder + statusline wrapper.** Emits `argus.budget.threshold_crossed` + `argus.session.ctx_changed` (the per-turn statusline data path is the emitter — **Lethe/Phase 9 listens on `argus.session.ctx_changed`, so this name is load-bearing**). 5h + 7d ladders; plateau backstop; 98% force-exit → Phase 6 SIGKILL.
- **Phase 6 — `artemis_bash` + process safety.** Emits `artemis.bash.{requested,succeeded,failed,rejected}` + `artemis.bash.queued`. Process-tree SIGKILL primitive (the PA-1 fix — `kill_agent` doesn't actually kill in V2). Safety-gate transformer = shape-now/logic-stubbed/LOUD (§8). `artemis.bash.command_classification_chain` = reserved V5 hold-eligible.

## FIRST task (small, before the phases) — crew-op emit-wiring + registry finalization
Dispatch ONE bounded sonnet worker to apply the **names-only migration in the event-name table §3**:
- Replace `build_default_type_registry()` provisional block (`event_router.py:269-294`) with the final passive/hold_eligible lists in table §3. Delete the 3 `argus.crew.*` provisional names + fix the docstring/example refs (lines 15, 353-355).
- Canonicalize both plugin manifests' `[[capabilities]] type="events"` blocks per table §3 (workforce: `workforce.*`/`argus.session.*`; hermes: `hermes.*`).
- Grep-fix every other hard-coded old name (table §3 item 4 lists them).
- **Zero router-mechanism churn** — Track A's frozen API is untouched; names-only. REVERT-PROVE not needed (no logic change) but run the 8-file test sweep green after.
This validates the table against real call-sites — surface any name that doesn't match a real emit/subscribe site back to me (table is source of truth; we adjust the table if a genuine site needs a name not in it).

## CROSS-CUTTING Wave-3 design item — session-launch-verification (NEW, Kyle ~12:26 CDT)
Read `~/Projects/ideas/kyle/argus-v3/2026-05-27-ceo-flag-artemis-session-launch-verification.md` + table §4. **Requirement:** the spawn primitive MUST verify a spawned session reached a ready/operational state (past CC folder-trust + `--dangerously-load-development-channels` + MCP init) before `.succeeded`; on failure → loud + self-clean + `argus.session.launch_failed`. Per design §10 ("Artemis owns launch + registration"), this is a property of the **core launch primitive** — so `hermes.spawn`, `workforce.crewmate`, and any worker-spawn inherit it automatically. **You own the launch-verification primitive in Artemis-core** (it likely shares Phase-4 Sentinel's session-health-check mechanism + ties to Phase-6 process-safety for the self-clean teardown). **Before any spawn-touching worker dispatches, write a short design note** (which phase hosts it, the health-check signal — responsive prompt / heartbeat / explicit ready signal, the self-clean teardown path) → `comms/`, flag me. TL-Hermes-Plugin's `hermes.spawn` will consume your primitive's interface (I'm coordinating that contract); the crews-fix `.claude/settings.json` pre-trust is the deterministic gate-avoidance, verification is the backstop.

## Disciplines (carry into every worker brief)
Sonnet 4.6 default for code workers (you=opus); bounded; incremental `-o` commits on `v3-build`; born-correct naming (`artemis_*`/`*_argus`/canonical events from this table); never silently fail (`RejectError`); road-network (full shape, stubbed leaves); absolute-path git from repo root; V3-pivot supersede-memory bootstrap step; triple-Enter dialog-dismiss + window-names on any launch. Budget is fresh (7d ~4%) — no longer a constraint, but stay disciplined (sonnet/bounded/incremental).

## Gate + reporting
Three-review-gate + iterate before declaring any phase complete (independent verification as you did Phase 1/2, NOT worker self-report). The event-type registry / emitter call-sites remain a danger file shared across 4/5/6 — assign clear per-phase ownership. Report to pm-artemis at each phase completion or if blocked / scope warrants a checkpoint. No push to `main`.
