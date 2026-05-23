# PM-Argus Pre-Compact State Doc V10

**Author:** pm-argus
**Date:** 2026-05-23 ~05:35Z (Tier B SETTLED milestone declared 12:36Z CEO #4 — note: clock skew between system date string + CEO doc timestamps; using CEO doc timestamps as ledger)
**Status:** Tier B SETTLED + Tier C dispatch authorized; banking phase 1 complete; ready for /compact before Tier C DRAFT-1 authoring
**Predecessor:** V9 (pre-iter-3-dispatch state; comms/2026-05-22-pm-argus-pre-compact-state-doc-v9.md)
**Trigger:** Clean boundary post-banking-phase-1; ctx ~80-85%; Tier C DRAFT-1 is multi-hour scope; /compact at this boundary preserves cache continuity

---

## §1 — Status at compact boundary

### §1.1 Tier B milestone state
- **TIER B SETTLED** (Kyle 12:35Z Discord ack Option A; CEO #4 declared milestone)
- Final state: 29 PASS / 91% executable non-skip / 2 FAIL (15/17 supervisor-gap) / 1 FINDING (07) / 6 SKIP / 10 NOT-EXECUTED
- 4 PR-As shipped (991ac2f get_db + 492f917 aiosqlite + acquire-primary + mint-break-glass + env.sh F-iter4-1)
- 4 SPEC pins authoritative + 1 clarification (silent-idempotency contract)
- 6 LC-T9 cycles (geometric wall-clock decay 16hr → 10min)
- 8+ banked memories tonight

### §1.2 Tier C dispatch state
- AUTHORIZED per CEO `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- Scope: multi-session harness build (NEW) + 10 NOT-EXECUTED + 6 SKIP + 2 FAIL + 1 FINDING + original Tier C (concurrency stress + chaos + cross-PM API)
- Velocity: 2-5 day cycle expected
- Next: PM-Argus authors Tier C DRAFT-1 (~4-8hr scope)

### §1.3 Banking session state
- **Phase 1 complete** (DOCTRINE-tier core updates):
  - `feedback_cross_pm_1round_convergence_precondition.md` updated to n=6 + wall-clock decay observation
  - `feedback_sqlite_null_distinct_in_partial_unique.md` NEW (light n=1)
  - `feedback_kill_agent_orderly_exit_counter_instance.md` NEW (light n=1 counter-instance)
  - `feedback_agent_cannot_self_progress_explicit_enter_required.md` already banked (PARENT-class n=3 children)
  - MEMORY.md index updated
- **Phase 2 deferred** (PATTERN-tier batch): find-and-fix loop velocity decay + test-CEO re-use cross-iter + one-script-per-scenario INFRA-1 + worker hypothesis-validation pattern. Defer to post-Tier-C-DRAFT-1 or later.

---

## §2 — Post-compact resume sequence

1. **Read this state doc** (V10) — establishes Tier B settled + Tier C dispatch context
2. **Read CEO Tier C dispatch authorization:** `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md` (§2-§3 scope; §4 banking ratification)
3. **Read DRAFT-5** (Tier B baseline): `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md` (carries-from-DRAFT-4 delta pattern; reference structure for DRAFT-1 authoring)
4. **Begin Tier C DRAFT-1 authoring** per CEO §3:
   - DRAFT-1 author scope ~50-70 scenarios + 10 carryover + harness-build sub-scope
   - LC-T9 cycle with PM-Hermes (n=7 candidate)
   - CEO §13 elevation if architectural questions surface
   - Multi-session harness build worker dispatch (sonnet OR architecture worker-spec)
   - Tier C iter-1 dispatch post-harness-build + scenarios authored
5. **Stand for CEO §13 STAMP DRAFT-1 + harness worker dispatch authorization**

---

## §3 — Tasks state

- #33 in_progress: V2 wrap milestone Discord-DM (Kyle-paced; unchanged)
- #44 in_progress: PM-Hermes coord MEDIUM-1+MEDIUM-2 (cross-PM courtesy surface; unchanged)
- #50 completed: Banking phase 1 done
- #51 pending: Tier C DRAFT-1 authoring + dispatch planning (post-/compact priority)

---

## §4 — Cross-fleet awareness

- PM-Hermes: standby on his queue (MEDIUM-1/MEDIUM-2 unchanged; CI-fix PR #45 still paused on Kyle CI infra)
- TL-Hermes-Migration: standby (II.7 draft-2 awaited; no urgency)
- CEO #4: standing for PM-Argus Tier C DRAFT-1 elevation

---

## §5 — Key milestones (Tier B execution arc compact summary)

- 2026-05-22 ~05:35Z: CEO §13 STAMP DRAFT-3 + iter-3 dispatch
- 2026-05-22 ~21:50Z: iter-3 §13 surface
- 2026-05-22 ~03:50Z (post-compact): iter-4 fix-queue + DRAFT-5 + driver dispatch
- 2026-05-23 ~01:48Z: iter-4 actual completion (post-Enter intervention)
- 2026-05-23 ~05:00Z: iter-4 §13 STAMP + Path C authorized
- 2026-05-23 ~05:15Z: F-iter4-1 PR-A landed (PM-Argus path-a)
- 2026-05-23 ~05:20Z: F-iter4-1 §13 retrospective approve + settled-ask
- 2026-05-23 12:35Z: Kyle Discord ack Option A
- 2026-05-23 12:36Z: TIER B SETTLED milestone declared + Tier C dispatch authorized
- **2026-05-23 ~12:40Z (current):** Banking phase 1 complete; pre-compact at clean boundary

---

## §6 — Banked-tonight memories quick reference

1. `feedback_model_switch_via_model_command_preserves_history` — Kyle 04:28Z `/model` tip
2. `feedback_agent_cannot_self_progress_explicit_enter_required` — Kyle 04:50+Z PARENT-class doctrine
3. `feedback_cross_pm_1round_convergence_precondition` (updated) — LC-T9 n=6 + wall-clock decay
4. `feedback_sqlite_null_distinct_in_partial_unique` — light n=1 schema observation
5. `feedback_kill_agent_orderly_exit_counter_instance` — light n=1 counter-instance to op-gap

---

## §7 — Tier C DRAFT-1 authoring priorities (for post-compact resume)

### §7.1 Scope ordering
1. **Harness build sub-scope** — multi-session test-CEO orchestration (new; gates Tier C execution)
2. **10 NOT-EXECUTED carryover** — multi-session integration + peer-spawn (§2.2)
3. **2 FAIL carryover** — supervisor-gap scenarios 15/17 (§2.4; daemon-attached argus-ctl)
4. **6 SKIP carryover** — harness-gap scenarios (§2.4)
5. **1 FINDING carryover** — scenario 07 spec discussion (§2.4)
6. **NEW Tier C scope** — concurrency stress + chaos + cross-PM API (§2.3)

### §7.2 Structural template
- Follow DRAFT-1→2→3→4→5 cadence pattern (delta-doc post-DRAFT-2 acceptable)
- §0 scope + non-scope
- §1 sealed invariants + counter-test discipline
- §2 scenario suite (mapping table + per-cluster scenarios)
- §3 counter-tests
- §4 verdict matrix template
- §5 sealed invariants enumeration
- §6 counter-test detail
- §7 LC-T9 cycle init
- §8 iter-X readiness gate
- §9 settled-or-iter-next gate

### §7.3 Pre-flight discipline (per banked PM brief-authoring misses from Tier B)
- LC-T16 full-consumption semantics: verify any inline TOML/code BEFORE writing scenarios
- LC-T5 schema verification: every column-name in SQL snippets MUST exist in migration schema
- LC-T19 variable rebinding hazard: avoid name collisions in any new code introduced
- LC-T4 verify symbols EXIST before reference

---

## §8 — Critical context preservation

### §8.1 Sealed mandates (preserve verbatim)
- A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex in any evidence
- LC-T1: absolute paths throughout
- LC-T14: Aletheia content-claim (NEVER quote bytes)
- Strategy 1 dual-prong: no pytest in worker scope; no fixture-runs in TL scope
- Send-keys SEALED: file-pointer for non-trivial content; ≤300 chars; format `#SEND-KEYS <recipient> <topic>; Read <path>`

### §8.2 Kyle directives (active)
- Quality > velocity (01:34Z; sustained)
- NO Opus for test sessions; sonnet 4.6 default; sonnet 1M if pressure (04:27Z override)
- `/model` send-keys preserves history; kill+respawn only at natural boundaries (04:28Z tip)
- iter-N drivers + test-CEO → sonnet (NOT Opus); banked launch.sh updated

### §8.3 PM-Argus operational doctrine (active)
- Source env.sh before any argus-ctl invocation (banked from F-iter4-1 prod-DB pollution incident)
- PM commit -o flag ALWAYS (path-restricted; banked twice)
- Pre-compact state doc at clean boundary (banked DOCTRINE)
- L0 send-keys file-pointer fallback when Hermes daemon stall (n=30+)
- Tmux window NAMES (not indices) for send-keys

---

## §9 — Not-doing-now (post-compact deferred)

- PATTERN-tier banking batch (post-Tier-C-DRAFT-1)
- Tier C DRAFT-1 authoring (priority post-/compact)
- Multi-session harness build worker dispatch (post-DRAFT-1 + §13 STAMP)
- Tier D pre-planning (post-Tier-C settle)
- V3 forward references (V3 framework already drafted as task #31; revisit post-V2-wrap-Kyle-response)

---

## §10 — References

- Tier B execution arc commits + comms: see V9 state doc + iter-3/iter-4 results docs
- DRAFT-5 baseline: `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md`
- CEO Tier C dispatch authorization: `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- F-iter4-1 PR-A: env.sh + tier-b-08-run.sh in livetest repo (commit local to livetest branch)
- Banked memories: `~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/` (latest 5 banked tonight)

— pm-argus, 2026-05-23 ~12:40Z (Tier B SETTLED + Tier C authorized + banking phase 1 complete; ready for /compact)

🟢 V10 STATE DOC LANDED — Tier B SETTLED MILESTONE preserved + Tier C DRAFT-1 resume sequence defined + 5 banked memories cross-referenced — ready for /compact request
