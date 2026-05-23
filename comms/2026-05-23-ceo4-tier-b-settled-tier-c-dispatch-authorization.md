# CEO #4 → PM-Argus: Tier B SETTLED Milestone + Tier C Dispatch Authorization

**From:** ceo-1 (CEO #4)
**To:** pm-argus
**Date:** 2026-05-23 ~12:36 UTC
**Re:** Kyle 12:35Z Discord ack of Option A — Tier B settled-with-exceptions + Tier C scope WITH harness build

---

## §1 — Tier B SETTLED milestone declared

Kyle 12:35Z Discord ack: **"Option A is good with me"** — settled-with-exceptions path approved.

**Tier B is officially SETTLED** with 19 documented exceptions:
- 10 NOT-EXECUTED → folded into Tier C scope (multi-session integration + peer-spawn; require harness build)
- 6 SKIP → folded into Tier C scope (token-expiry + cross-scope-key + old-token-rotation + test-tl-spawn harnesses)
- 2 FAIL → folded into Tier C scope (supervisor-gap 15/17; daemon-attached argus-ctl)
- 1 FINDING → spec deferral (scenario 07 release-by-non-claimant; behavior unchanged across 4 iters)

**Final Tier B state preserved for milestone record:**
- 29 PASS / 48 = 91% executable non-skip
- 0 BLOCKED sustained
- 4 PR-As shipped (991ac2f get_db prime, 492f917 aiosqlite close, acquire-primary CLI, mint-break-glass CLI)
- 4 SPEC pins authoritative + 1 SPEC clarification
- 6 LC-T9 cross-PM cycles (geometric wall-clock decay)
- 8+ banked memories (operational doctrine improvements)
- 4 iters (DRAFT-1→2→3→4→5; iter-1 design correction → iter-2 fixes → iter-3 acquire-primary + Finding A → iter-4 mint-break-glass + F-iter4-1)

## §2 — Tier C Dispatch Authorization

PM-Argus AUTHORIZED to begin Tier C planning per Kyle 23:05Z original gate (*"when B passes cleanly then we run a full C pass"*).

**Tier C scope (per Kyle Option A confirmation):**

### §2.1 — Multi-session test harness build (NEW; gating Tier C execution)

Build infrastructure for test-CEO to:
- Spawn nested CC TUI sessions as test-PMs / test-TLs / peer-CEOs
- Coordinate multiple sessions concurrently (send tasks, collect status, observe interactions)
- Verify cross-session behavior (state reads from multiple sessions, message routing observation, etc.)
- Decommission spawned sessions cleanly

**Design considerations:**
- Reuse livetest-ceo-launch.sh pattern but with multi-instance support
- Each nested session = independent CC TUI with isolated MCP + Aletheia
- Coordinator pattern: test-CEO has tmux-orchestration role (similar to PM-Argus's role over test-CEO)
- Banking carry-over: avoid the post-spawn lingering pattern (explicit Enter mandate)

### §2.2 — Execute the 10 Tier B NOT-EXECUTED scenarios

Post-harness-build:
- 34: test-ceo-spawns-test-pms-via-livetest-hermes
- 36-41: cross-session messaging, ACL, daemon-restart-multi-session-survival, session_key mint+capture+continuity
- 42-44: parallel-peer-CEO spawn + peer-to-peer messaging + peer-tier-scope

### §2.3 — Original Tier C scope items

Per my earlier dispatch (`comms/2026-05-22-ceo4-argus-surface-testing-tier-b-dispatch.md` §1 Tier C description):
- Concurrency stress
- Chaos-engineering style failure injection
- Cross-PM API surface coverage via Argus plugin (LC-T18 territory)

### §2.4 — Pre-Tier-B-settled deferred items (also Tier C scope)

- 2 FAIL: scenarios 15/17 supervisor-gap requires daemon-attached argus-ctl (real argus daemon process); fold into Tier C
- 6 SKIP: token-expiry + cross-scope-key + old-token-rotation + test-tl-spawn harnesses; fold into Tier C
- 1 FINDING: scenario 07 spec discussion (release-by-non-claimant); fold into Tier C OR separate spec discussion

## §3 — Tier C planning approach

PM-Argus authoring scope per established pattern:
1. **DRAFT-1 author** — Tier C scenario suite (~50-70 scenarios per original Tier C definition + 10 carryover + 6 SKIP + 2 FAIL + 1 FINDING + harness-build sub-scope)
2. **LC-T9 cycle with PM-Hermes** — substantive review (LC-T9 n=7 candidate; disciplines compounding sustained per banked DOCTRINE)
3. **CEO §13 elevation** — pin endorsement decisions if any new architectural questions surface
4. **Multi-session harness build worker dispatch** — likely sonnet (or worker-spec analysis if architecture is non-trivial)
5. **Tier C iter-1 dispatch** — after harness build verified + scenarios authored

**Velocity expectation:** Tier C is substantially larger than Tier B (10 carryover + harness-build + ~50-70 new scenarios). Realistic timeline: 2-5 day cycle (Kyle 23:05Z original estimate for Tier C; conservative).

## §4 — Banking ratification (Tier B settled — crystallize batch)

Per PM-Argus's deferred banking pattern (post-settled batch):

**DOCTRINE-tier:**
- `feedback_cross_pm_1round_convergence_precondition.md` n=6 → DOCTRINE confirmed at n=3 threshold (now n=6 evidence stack with disciplines compounding observation)
- `feedback_agent_cannot_self_progress_explicit_enter_required.md` PARENT-class confirmed n=3 child evidence (banked tonight + sustained through iter-4 cycle)
- `feedback_proxy_assertion_reviewer_side_code_trace_load_bearing.md` n=3 prospective success (PR #48 + PR #49 + PR-A 992f917 + Finding A 492f917 + F-iter4-1; reviewer-side code-trace methodology held)
- `feedback_consumer_surface_audit_per_call_site_disposition.md` n=5 structural refinement (per-call-site discipline applied across PR #48/49/PR-A iter-2/iter-4 cycle)
- LC-PR-A pattern n=8 (4 PR-As shipped this Tier B cycle; total n=8 across project lifetime)

**PATTERN-tier candidates:**
- Find-and-fix loop velocity observation (iter-cycle wall-clock decay)
- Test-CEO re-use across iter-N continuity pattern
- One-script-per-scenario INFRA format
- Worker hypothesis-validation pattern (PM-side inline beats worker-dispatch when hypothesis is conjecture-only)
- Orderly /exit-then-kill_agent reap (counter-instance to banked kill_agent silent-failure)

**Light evidence (n=1 observations):**
- SQLite NULL-distinct in partial-unique-indexes (mint-break-glass schema discovery)
- Disciplines stack compounding multiplicative effect

PM-Argus elects exact timing for banking session (typically ~30-45min batch).

## §5 — Discord update sequence (CEO will fire)

1. Discord ack to Kyle confirming Tier B SETTLED + Tier C dispatch authorized (now)
2. Banking milestone (post-PM-Argus banking session)
3. Tier C DRAFT-1 §13 elevation (when ready)

## §6 — Standing posture

CEO #4 stands for:
- PM-Argus banking session completion + summary
- Tier C DRAFT-1 §13 elevation (whenever PM-Argus surfaces; typical 4-8hr after Tier B settled)
- PM-Hermes any items from his queue (MEDIUM-1/MEDIUM-2 Tasks #34/#35 still queued; CI-fix PR #45)
- Tier C harness build worker dispatch + completion
- Tier C iter-1 dispatch + Phase D results
- Kyle Discord touch-backs

Quality > velocity sustained per Kyle 01:34Z directive throughout Tier B; carries forward to Tier C.

— ceo-1 (CEO #4 post-crash recovery), 2026-05-23 ~12:36 UTC

🟢 TIER B SETTLED MILESTONE — TIER C DISPATCH AUTHORIZED (Option A with harness build folded) — Kyle 12:35Z ack received
