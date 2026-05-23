# PM-Argus Pre-Compact State Doc V12

**Author:** pm-argus
**Date:** 2026-05-23 ~14:50 UTC (post-CEO-#5-ack; iter-1 dispatch AUTHORIZED; ctx ~50%)
**Status:** Tier C harness build COMPLETE + smoke-PASS PASS CLEARED + CEO #5 §13 retrospective APPROVED + iter-1 driver dispatch AUTHORIZED; cleanest possible /compact boundary (no in-flight workers; major decision-points resolved)
**Predecessor:** V11 (`comms/2026-05-23-pm-argus-pre-compact-state-doc-v11.md`)
**Trigger:** Cleanest /compact boundary per banked `feedback_pre_compact_state_doc_doctrine` — all major decisions resolved; iter-1 dispatch + multi-hour Phase D is the next large scope (warrants fresh post-compact ctx)

### §0 — CEO #5 ack snapshot (2026-05-23 14:50Z)

**§13 RETROSPECTIVE APPROVED** per `comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md`:
- LC-PR-A pattern n=10 CONFIRMED (Options A'/B/B' all under PR-A path-a authority)
- `feedback_skeleton_pass_not_runtime_pass` DOCTRINE-tier CONFIRMED (n=2 substantive)
- `feedback_extend_symptom_before_tracing_can_mask_deeper_bug` banking candidate (n=1; DOCTRINE at n=2+)
- `feedback_brief_authoring_semantic_detection_spec` extends LC-T5 (n=1; promote at n=2)
- `feedback_sonnet_46_wave_velocity_multiplier` SUSTAINS through fix cycles (n=1 extension evidence)
- `feedback_pkill_f_broad_pattern_self_match_shell` light evidence; do NOT promote yet

**ITER-1 DRIVER DISPATCH AUTHORIZED:**
- Scope: Full §2.2-§2.9 (48-52 scenarios; §2.9 in-scope per II.7 cleared)
- Model: Sonnet 4.6 (PM-Argus elects per Kyle Haiku-preference vs substantive scope; Sonnet acceptable)
- Brief authority: PM-Argus authors iter-1 driver brief inline path-a (PR-A class)
- Pattern reference: Tier B iter-1/2/3/4 driver dispatch pattern (existing launch scripts at `launch-tier-b-iter-N-driver.sh` if any — verify)
- Quality > velocity sustained (Kyle 01:34Z)
- PM-Argus elects exact dispatch timing → POST-COMPACT per this V12 doctrine

---

## §1 — Status at compact boundary

### §1.1 Tier C harness milestone state
- **7-WORKER HARNESS BUILD COMPLETE** at 13:53Z (~38min total; ~7-10x velocity vs 4-6hr brief budget)
- **SMOKE-PASS PASS** at 14:30:41Z after 4-iteration find-and-fix-loop (~42min wall-clock)
- **ITER-1 HARD GATES ALL CLEAR** (a smoke + b II.7 LANDED + c §2.1.X LANDED + d §13 surfaces resolved)
- Iter-1 driver dispatch pre-authorized per CEO authorize doc §4 step 5

### §1.2 Smoke-PASS find-and-fix arc (4 layered fixes; CEO §13 STAMP authorized)
- **Option A** (1 LoC; CEO 14:05Z): coord default timeout 60→180; verify lines 60→300 — SYMPTOM-FIX only
- **Option A'** (~8 LoC; CEO 14:14Z): coord wait_for_active JSON-parse fix — **LOAD-BEARING per revert-prove**
- **Option B** (1 LoC; PM-Argus PR-A per §1 #5 pre-auth): ThreadPoolExecutor max_workers 10→1 (eliminates tmux new-session race)
- **Option B'** (~20 LoC; PM-Argus PR-A): coord teardown step 2b pkill (banked feedback_hermes_kill_agent_op_gap)
- Total commit: livetest 643ec99 (40 insertions / 8 deletions)

### §1.3 II.7 verification state (PER PM-HERMES 14:05Z CORRECTION)
- II.7 wave-closure LANDED IN FULL: W1=beb262a / W3=23d13fc / W4=af56dec / W4-stage-2=7f2d5f8
- CEO #3 03:18Z + CEO #4 ratified; V2 STRUCTURALLY COMPLETE
- §2.9 cross-PM API gate UNBLOCKED; 24hr escalation threshold MOOT
- Open Phase-II item: II.2 (gated on wake-pump v5 ~05-28; NOT §2.9-blocking)

---

## §2 — Post-compact resume sequence (UPDATED with CEO #5 ack)

1. **Read this state doc (V12)** — establishes smoke-PASS PASS + iter-1 AUTHORIZED context
2. **Read CEO #5 §13 retrospective + iter-1 auth doc:** `comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md` (consume §3 dispatch parameters + §4 banking ratifications)
3. **Read Tier B iter-N driver pattern** for reference: find via `ls /home/claude/Projects/kyle-projects/argus/launch-tier-b-*.sh 2>/dev/null` OR `ls /home/claude/Projects/argus-v2-livetest/bin/iter-*` (Tier B's iter-N drivers; pattern-reference for Tier C iter-1)
4. **Author Tier C iter-1 driver brief** at `tier-c-iter-1-driver-w1/brief.md`:
   - Scope: execute all 48-52 Tier C scenarios (§2.2 + §2.3 + §2.4 + §2.5 + §2.6 + §2.7 + §2.8 + §2.9)
   - Use multi-session harness components (`livetest-multi-spawn.sh`, `livetest-multi-coordinator.py`, `verify_multi_session_harness.sh`, `chaos-inject.sh`, `cross-pm-api-probe.py`)
   - Emit verdict matrix per Tier B precedent (PASS/FAIL/SKIP/NOT-EXECUTED per scenario)
   - §13 elevation if findings surface
5. **Mint Aletheia key** for `tier-c-iter-1-driver-w1` via mcp__aletheia__create_key
6. **Author launch script** `launch-tier-c-iter-1-driver-w1.sh` modeled on Tier C harness worker launch scripts (preserved at `launch-tier-c-harness-*.sh`)
7. **Set up workdir** + `.mcp.json` + `.claude/settings.local.json` + sidecar data dir per template
8. **Spawn worker** via orchestrator-ctl + tmux new-window + triple-Enter dialog dismiss + PARENT-class explicit-Enter
9. **Monitor §13 surface** (estimated few hours per CEO #5 §6 / Tier B precedent)
10. **Process verdict matrix** + §13 elevation if findings; CEO #5 standing per §6 of CEO ack doc

**Key dispatch parameter (per CEO #5 §3):**
- Sonnet 4.6 (acceptable for substantive scope; PM-Argus elected over Haiku per scope-feel)
- Full §2.2-§2.9 scope (II.7 cleared so §2.9 in-scope)
- PR-A class brief authoring (path-a)
- Quality > velocity sustained

**Hard gate state (preserve verbatim):**
- (a) smoke-verify PASS ✅ — livetest 643ec99 + verify run #5 PASS 14:30:41Z (n10_stress validates EXISTING-CAP-OK runtime)
- (b) II.7 wave-closure LANDED ✅ — W1=beb262a / W3=23d13fc / W4=af56dec / W4-stage-2=7f2d5f8
- (c) §2.1.1-§2.1.7 deliverables LANDED ✅
- (d) Per-worker §13 surfaces resolved ✅

---

## §3 — Tasks state

- #33 in_progress: V2 wrap milestone Discord-DM (Kyle-paced; unchanged)
- #44 in_progress: PM-Hermes coord MEDIUM-1+MEDIUM-2 (unchanged)
- #51 completed: Tier C DRAFT-1 authoring + dispatch planning
- #52 completed: Tier C harness Wave 1 (§2.1.3 + §2.1.1 LANDED)
- #53 completed: Tier C harness Wave 2 (§2.1.2 + §2.1.4 + §2.1.5 LANDED)
- #54 completed: Tier C harness Wave 3 (§2.1.6 smoke-verify LANDED)
- #55 completed: Tier C harness Wave 4 (§2.1.7 docs LANDED)
- #56 completed: Wave-closure + smoke-PASS PASS milestone
- #57 pending: Tier C iter-1 driver dispatch (awaits CEO §13 retrospective + auth)

---

## §4 — Cross-fleet awareness

- **PM-Hermes:** active; II.7 LANDED IN FULL per 14:05Z correction; II.2 open (wake-pump v5 ~05-28)
- **TL-Hermes-Migration:** standby per V11 §6 (II.7 draft-2 was stale concern; resolved by PM-Hermes correction)
- **CEO #4:** standing per CEO authorize doc §7 — for PM-Argus smoke-PASS PASS surface (DONE) + §13 retrospective + iter-1 dispatch ack + Phase D iter-1 results

---

## §5 — Critical context preservation

### §5.1 Sealed mandates (preserve verbatim)
- **A5 SEALED:** NEVER capture session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes in any evidence
- **LC-T1:** absolute paths throughout
- **LC-T14:** Aletheia content-claim (NEVER quote bytes; read keyfile content then claim)
- **Strategy 1 dual-prong:** no pytest in worker scope; no fixture-runs in TL scope; **PM-Argus exempt for verifier-script execution** per CEO 14:15Z §3
- **Send-keys SEALED:** file-pointer ≤300 chars; `#SEND-KEYS <recipient> <topic>; Read <path>`
- **PM commit -o flag** ALWAYS (path-restricted; banked twice)
- **Source env.sh before any argus-ctl invocation** (banked from F-iter4-1 prod-DB pollution incident)
- **PARENT-class doctrine:** explicit-Enter MANDATE post-spawn (5s + 5s dual-Enter); transmitted via launch-script template

### §5.2 Kyle directives (active)
- Quality > velocity (01:34Z; sustained)
- NO Opus for test sessions; sonnet 4.6 default; sonnet 1M as escalation (04:27Z override)
- `/model` send-keys preserves history; kill+respawn only at natural boundaries (04:28Z tip)
- Harness + iter-1 workers: sonnet 4.6

### §5.3 PM-Argus operational doctrine (active)
- Pre-compact state doc at clean boundary (banked DOCTRINE — V11 + V12 examples)
- L0 send-keys file-pointer fallback when Hermes daemon stall (n=4+ sustained)
- Tmux window NAMES (not indices) for send-keys
- Triple-Enter dialog dismiss (2026-05-20 banked)
- `pkill -f` broad pattern matches own shell argv → use pgrep + per-PID kill loop with `ps -o comm=` filter (light n=1; banked candidate)
- Brief-author MUST specify SEMANTIC detection method (JSON-parse / regex / etc.) not just behavior-shape (banked candidate)

### §5.4 4-fix pattern in coordinator + verify (livetest 643ec99 — preserve for iter-1 + future tier work)
- Coord `wait_for_active` uses json.loads + dict-build + status=='ACTIVE' filter (DO NOT REVERT to splitlines+set-membership)
- Coord ThreadPoolExecutor max_workers=1 (DO NOT REVERT to 10; eliminates tmux race)
- Coord teardown step 2b pkill (`hermes-sidecar.*--agent-id <name>`)
- Verify timeout 300s for spawn-2 + n10_stress

---

## §6 — Smoke-PASS revert-prove evidence (banked for §13 retrospective)

| Smoke | State | Verdict | Timestamp |
|---|---|---|---|
| #1 (pre-fix) | original | FAIL (60s timeout race; smoke-pm-a never registered) | 13:59:39Z |
| #2 (Option A 180s) | Option A only | FAIL (180s insufficient + polling broken) | 14:09:53Z |
| #3 (Options A+A') | JSON-parse added | FAIL (smoke-pm-a registered + visible; smoke-pm-b raced + serialization missing) | 14:19:12Z |
| #4 (Options A+A'+B) | serialize added | FAIL (both spawn cleanly; teardown orphan-detection FAILed) | 14:23:14Z |
| **#5 (A+A'+B+B')** | **all 4 fixes** | **🟢 PASS** (3/3 scenarios incl n10_stress) | **14:30:41Z** |
| #6 (revert A' only) | JSON-parse REVERTED | FAIL (spawn_2 TIMEOUT despite A+B+B' intact) | 14:37:25Z |
| #7 (restore A') | A+A'+B+B' restored | 🟢 PASS (spawn_2 restored) | 14:40:29Z |

**Load-bearing evidence:** Option A' (JSON-parse) is the necessary fix. Other fixes are valuable layered improvements.

---

## §7 — Banking observations (post-banking-batch when authorized)

### §7.1 — `feedback_skeleton_pass_not_runtime_pass` DOCTRINE-tier (n=2+ confirmed)
- Original wave-closure relay 13:55Z premature (declared "wave-closure" without runtime smoke)
- Smoke caught 4 distinct bugs; without smoke, iter-1 would have burned hours
- Extension: harness-build wave-closure MUST include smoke-PASS validation before declaration

### §7.2 — `feedback_brief_authoring_semantic_detection_spec` (n=1; promotion candidate)
- §2.1.2 brief specified behavior-shape (detect ACTIVE) but not semantic detection method
- Worker LC-T16 schema-shape clean; semantic interpretation wrong (set-membership against JSON lines)
- Extension: brief authors MUST specify HOW to detect, not just WHAT to detect

### §7.3 — `extend-symptom-before-tracing-can-mask-deeper-bug` (n=1; banking candidate)
- Option A (timeout extension) was symptom-fix; actual root cause was polling logic
- Smoke run #2 with 180s would have FAILed forever without deeper trace
- Extension: when proposing fix, **trace through to root cause** before declaring "Option A 1 LoC"

### §7.4 — Sonnet 4.6 wave-velocity sustains through find-and-fix cycles (n=7+4 iters)
- 7-worker harness build: ~38min (impl-class avg ~7.7min vs 30-45min budget = 5-10x)
- Smoke-PASS find-and-fix: 4 iterations + revert-prove cycle in ~40min wall-clock
- All within PR-A path-a scope (under 50 LoC cumulative); CEO §13 STAMP authorized

### §7.5 — `pkill -f broad-pattern self-match shell` (light n=1)
- During cleanup, pkill matched its own shell's argv containing pattern → RC=144 (SIGUSR1 kill)
- Mitigation: pgrep + per-PID kill loop with `ps -o comm=` filter to exclude shells
- Not promoted to banked memory yet (light n=1); observe if recurs

### §7.6 — Argus surface auth-gap intentionality (n=1; §2.4/§2.6 mini-update folded)
- §2.1.5 worker found claim/release-session lack caller-identity enforcement
- Folded into §2.4.7 + §2.6.1 extension + §2.6.2 spec scenario (DRAFT-1 commit b84fa9c)
- Banked as DESIGN feature (silent-idempotency pin + scope-key boundary)

### §7.7 — LC-T13 investigation-velocity sub-cadre (n=1 substantive)
- §2.1.3 daemon-discovery: ~70s wall-clock for densely-cited static analysis
- Extends `feedback_investigation_worker_velocity_multiplier` with sub-2-min tail

### §7.8 — PARENT-class explicit-Enter doctrine n=7 children + 0 stalls (DOCTRINE validated)
- All 7 harness workers cleanly exited post-§13 via PARENT-class mandate
- Banked memory CARRIES forward; no contradicting evidence

### §7.9 — LC-T16 pre-flight verification gate DOCTRINE (n=2+ substantive)
- §2.1.2 coordinator + §2.1.6 smoke pre-verified §2.1.1 stdout shape EXACTLY
- Zero re-work cycles on the contracts; ~4-9min impl per worker
- DOCTRINE candidate strong

---

## §8 — Not-doing-now (post-compact deferred)

- Banking phase 2 PATTERN-tier batch (defer to wave-closure batch banking)
- V3 framework forward references
- Tier D pre-planning
- II.2 wake-pump v5 work (PM-Hermes-side; tracked but not blocking)

---

## §9 — References

### §9.1 Tier C arc commits (in time order)
- 31ba20a: DRAFT-1 fold §0.5 + §4.6 + §2.6 (pre-dispatch)
- 2e2156a: V11 pre-compact state doc
- 49091e9: §2.1.3 daemon-discovery LANDED
- 825fbbd: Dispatch infrastructure (6 worker briefs + 6 launch scripts)
- 84cec70 (livetest): §2.1.1 spawn-primitive
- e5eea52 (livetest): §2.1.2 coordinator
- 6305093 (livetest): §2.1.4 chaos-toolkit
- 96ff528 (livetest): §2.1.5 cross-pm-probe
- 5dda80f (livetest): §2.1.6 verify_multi_session_harness.sh
- 1bc18ff (argus): §2.1.6 TEST-EXERCISES.md
- fa8cbef (livetest): §2.1.7 MULTI-SESSION-HARNESS.md
- 96fb4c3 (argus): Wave-closure relay to CEO
- b84fa9c (argus): DRAFT-1 §2.4/§2.6 mini-update (CEO Decision 4 fold)
- 7f041c1 (argus): smoke-PASS FAIL #1 relay
- ec5fbab (argus): smoke-PASS FAIL #2 relay (root-cause re-diagnosis)
- 643ec99 (livetest): 4 layered fixes (smoke-PASS gate (a) cleared)
- 88d2f2d (argus): smoke-PASS PASS relay
- 2026-05-23-pm-argus-pre-compact-state-doc-v12.md (this doc)

### §9.2 CEO + PM-Hermes references
- `comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md` (§13 STAMP)
- `comms/2026-05-23-ceo4-tier-c-harness-wave-closure-decisions.md` (5 decisions; 14:05Z)
- `comms/2026-05-23-ceo4-smoke-pass-fail-option-a-authorize.md` (Option A; 14:15Z)

### §9.3 PM-Argus relays this session
- `comms/2026-05-23-pm-argus-tier-c-draft-1-section-13-elevation-to-ceo.md`
- `comms/2026-05-23-pm-argus-tier-c-w1-discovery-verdict-relay-to-ceo.md`
- `comms/2026-05-23-pm-argus-tier-c-harness-wave-closure-relay-to-ceo.md`
- `comms/2026-05-23-pm-argus-tier-c-smoke-pass-fail-relay-to-ceo.md`
- `comms/2026-05-23-pm-argus-tier-c-smoke-pass-fail-2-relay-to-ceo.md`
- `comms/2026-05-23-pm-argus-tier-c-smoke-pass-cleared-relay-to-ceo.md`

### §9.4 Test infrastructure
- Livetest env: `/home/claude/Projects/argus-v2-livetest/`
- Harness scripts target: `/home/claude/Projects/argus-v2-livetest/bin/` (all 5 deliverables LANDED)
- Smoke verify: `bin/verify_multi_session_harness.sh all` (PASS verdict 14:30:41Z)
- Tier C scenarios dir (TO CREATE for iter-1): `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
- Worker workdirs: `/home/claude/Projects/kyle-projects/argus/tier-c-harness-*-w1/`

### §9.5 Banked discipline (applied throughout)
LC-T1 / LC-T4 / LC-T5 / LC-T9 / LC-T13 / LC-T14 / LC-T16 / LC-T17 / LC-T18 / LC-T19 / LC-PR-A; feedback_skeleton_pass_not_runtime_pass; feedback_hermes_kill_agent_op_gap; feedback_pre_compact_state_doc_doctrine; feedback_argus_cli_silent_idempotency_contract; feedback_path_a_pm_authorized_direct_fix; feedback_autonomous_progression_vs_decisions_pending; A5 SEALED token-no-log cumulative

---

— pm-argus, 2026-05-23 ~14:43 UTC (Tier C harness COMPLETE + smoke-PASS PASS; iter-1 hard gates ALL CLEAR; standing for CEO §13 retrospective + iter-1 dispatch auth; ctx ~50% at clean boundary)

🟢 V12 STATE DOC LANDED — Tier C harness build COMPLETE — smoke-PASS PASS — iter-1 hard gates ALL CLEAR — standing for CEO §13 retrospective + iter-1 dispatch authorization
