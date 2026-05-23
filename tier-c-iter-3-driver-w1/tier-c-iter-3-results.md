# Tier C Iter-3 Results

**Worker:** tier-c-iter-3-driver-w1
**Run date:** 2026-05-23
**Run window:** 13:39:15 CDT – 13:58:12 CDT (18m 57s)
**Authorization:** CEO PRE-AUTHORIZED AUTO-SETTLE (§13 delegated to driver)
**Iter-3 commit:** 97716e8 (fix-queue LANDED state)

---

## §0 — Identity + timestamps

- Worker: tier-c-iter-3-driver-w1 (sonnet 4.6, pm-argus child)
- Aletheia claim: id=5980b118-641c-45ee-8805-05fedbf84dd8, entry_scope=pm-argus
- Phase B (dispatch): ~13:30Z CDT
- Phase C (execution): 13:39:15–13:58:12 CDT
- test-CEO: fresh-spawn (livetest-ceo, ctx:34% at completion)
- Livetest daemon: PID 1843798 (restarted at session start; DOWN on pre-flight check)
- Run log: `/tmp/iter-3-run.log` + `/home/claude/Projects/argus-v2-livetest/logs/iter-3-run-20260523-133915.log`

---

## §1 — Verdict summary

| Category | Iter-3 | Iter-2 | Delta |
|---|---|---|---|
| **PASS** | **31** | 28 | +3 |
| FAIL | 11 | 13 | -2 |
| SKIP | 11 | 12 | -1 |
| FINDING | 1 (LOW) | 1 (LOW) | = |
| **Total** | **54** | **54** | — |
| Executable (non-SKIP) | 43 | 42 | +1 |
| **PASS rate (executable)** | **72.1% (31/43)** | 66.7% (28/42) | +5.4pp |
| PASS rate excl-ENV (06/31/36/37) | 79.5% (31/39) | 77.8% (28/36)* | +1.7pp |
| PASS rate excl-ENV-extended (+ 08) | 81.6% (31/38) | — | — |

*iter-2 excl-ENV denominator used 6-scenario cluster (06/08+cascade chain); adjusted to 4-scenario for comparability.

**AUTO-SETTLE target: PASS rate excl-ENV ≥86%.** Actual: 79.5%. NOT MET.

---

## §2 — Per-scenario verdict matrix (54 rows)

| # | Scenario ID | Sev | Iter-2 | Iter-3 | Delta |
|---|---|---|---|---|---|
| 01 | ceo-spawns-test-pms | med-CRIT | PASS | **PASS** | = |
| 02 | ceo-spawns-tls-via-pms | med | PASS | **PASS** | = |
| 03 | cross-session-messaging-routes | med-CRIT | PASS | **PASS** | = |
| 04 | concurrent-argus-surface-via-sessions | med | PASS | **PASS** | = |
| 05 | cross-session-acl-boundaries | CRIT | PASS | **PASS** | = |
| 07 | session-key-mint-multi-session | CRIT | PASS | **PASS** | = |
| 09 | parallel-peer-ceo-spawn | med | FAIL | **PASS** | ✓ P1 cascade resolved |
| 10 | peer-to-peer-messaging-routing | med | FAIL | **PASS** | ✓ P1 cascade resolved |
| 11 | peer-tier-scope-boundary | CRIT | PASS | **PASS** | = |
| 12 | concurrent-peer-claims-overlapping | CRIT | PASS | **PASS** | = |
| 13 | auth-token-expiry-rejection | CRIT | SKIP | **SKIP** | = |
| 14 | break-glass-rotation-old-token-rejection | CRIT | PASS | **PASS** | = |
| 15 | cross-scope-key-multi-surface | CRIT | SKIP | **SKIP** | = |
| 16 | test-tl-spawn-via-livetest | med | FAIL | **PASS** | ✓ P1 cascade resolved |
| 17 | admin-op-non-admin-multi-surface | CRIT | PASS | **PASS** | = |
| 18 | aletheia-key-bootstrap-cross-scope-collision | med | FAIL | **FAIL** | dup_rejected=0 — real auth bug now unmasked (was cascade in iter-2) |
| 18a | cli-claim-non-claimant-silent-idempotency | LOW | PASS | **PASS** | = |
| 19 | cli-upgrade-plugin-happy | med-CRIT | FAIL | **FAIL** | supervisor-gap (known persistent) |
| 20 | cli-rollback-plugin-happy | med | SKIP | **SKIP** | prereq 19 failed |
| 21 | cli-release-by-non-claimant-spec | LOW | FINDING | **FINDING** | LOW/STAMP (rel_rc=0 state_unchanged=NO; same as iter-2) |
| 21a | auth-gate-scope-vs-caller-identity | LOW | PASS | **PASS** | = |
| 22 | concurrency-N-claimants-single-session | CRIT | PASS | **PASS** | = |
| 23 | concurrency-N-heartbeats-single-session | med | PASS | **PASS** | = |
| 24 | concurrency-N-claims-different-sessions | med | FAIL | **FAIL** | SQLite contention (known persistent) |
| 25 | concurrency-mixed-ops-burst | med | PASS | **PASS** | = |
| 26 | concurrency-claim-release-cycle | med | PASS | **PASS** | = |
| 27 | concurrency-break-glass-mint-race | CRIT | FAIL | **FAIL** | rc_a=1 rc_b=1 active_tokens=0 — real concurrency bug unmasked |
| 28 | concurrency-rotate-break-glass-race | CRIT | PASS | **PASS** | = |
| 29 | concurrency-upgrade-rollback-race | CRIT | PASS | **PASS** | = |
| 30 | concurrency-stress-sustained | med | SKIP | **SKIP** | OPTIONAL deferred |
| 34 | chaos-state-db-lock-held | med | PASS | **PASS** | = |
| 35 | chaos-tmux-pane-sigterm | med | PASS | **PASS** | = |
| 38 | chaos-kill-primary-mid-upgrade | CRIT | PASS | **PASS** | = |
| 39 | chaos-manifest-corruption-mid-upgrade | CRIT | PASS | **PASS** | = |
| 40 | chaos-aletheia-db-corruption | CRIT | SKIP | **SKIP** | OPTIONAL |
| 41 | crosspm-peer-pm-cli-invocation | CRIT | PASS | **PASS** | = |
| 42 | crosspm-request-info-via-hermes | med | PASS | **PASS** | = |
| 43 | crosspm-status-report-rejection | med | PASS | **PASS** | = |
| 44 | crosspm-task-assign-rejection | med | PASS | **PASS** | = |
| 45 | crosspm-argus-plugin-message-routing | CRIT | SKIP | **SKIP** | plugin not loaded |
| 46 | crosspm-argus-plugin-acl-enforcement | CRIT | SKIP | **SKIP** | plugin not loaded |
| 47 | crosspm-effective-sender-discipline | med-CRIT | SKIP | **SKIP** | plugin not loaded |
| 48 | crosspm-argus-plugin-lifespan-integration | med | SKIP | **SKIP** | plugin not loaded |
| 49 | crosspm-argus-plugin-recv-from-external | CRIT | SKIP | **SKIP** | plugin not loaded |
| 50 | crosspm-aletheia-key-cross-scope-via-plugin | CRIT | SKIP | **SKIP** | plugin not loaded |
| 51 | crosspm-failed-key-bootstrap-rejection | CRIT | PASS | **PASS** | = (zero-key rejected; LC-T21 holds) |
| 52 | crosspm-argus-plugin-mcp-tool-exposure | med | PASS | **PASS** | = |
| **CHAOS-AT-END (P1 block — positions 48-54)** |||||
| 06 | daemon-restart-multi-session-survival | CRIT | FAIL | **FAIL** | ENV-LIMIT: daemon no auto-respawn |
| 08 | session-key-continuity-daemon-restart | CRIT | FAIL | **FAIL** | kill_rc=1 respawn_ok=0 — ENV-LIMIT candidate (moved to chaos-at-end per P1; still fails) |
| 31 | chaos-daemon-sigkill-mid-claim | CRIT | FAIL | **FAIL** | respawn_ok=0 — ENV-LIMIT; P2 cleanup trap added but test body still ENV-LIMIT |
| 32 | chaos-sidecar-sigkill-mid-heartbeat | med | SKIP | **FAIL** | SKIP→FAIL: kill_rc=1 orphan_post=1 — newly executable; sidecar cleanup issue |
| 33 | chaos-state-db-truncate-mid-write | CRIT | FAIL | **FAIL** | trunc_claim_rc=0(expect_nonzero) — DB auto-recreate; same as iter-2 |
| 36 | chaos-filesystem-readonly-mid-write | CRIT | FAIL | **FAIL** | fs_rc=32 claim_rc=0(expect_nonzero) — ENV-LIMIT: no sudo |
| 37 | chaos-daemon-restart-with-active-claims | CRIT | FAIL | **FAIL** | respawn_ok=0 — ENV-LIMIT; P2 cleanup trap added but test body still ENV-LIMIT |

---

## §3 — Findings inventory

### FINDING-1: tier-c-21 — release-session by non-claimant (LOW/STAMP)

- Evidence: rel_rc=0 state_unchanged=NO pre=pm-A-21|active post=pm-A-21|released
- Non-claimant can mutate session state. Same behavior as iter-1 and iter-2.
- Classification: LOW/STAMP (same as iter-2; CEO §4 Decision-4)
- Severity: LOW (not CRITICAL)

### Zero CRITICAL findings ✓

---

## §4 — Iter-2 → Iter-3 delta analysis

### Scenarios that IMPROVED (FAIL→PASS)
| Scenario | Iter-2 | Iter-3 | Fix |
|---|---|---|---|
| tier-c-09 | FAIL | **PASS** | P1: 08 moved to chaos-at-end (cascade resolved) |
| tier-c-10 | FAIL | **PASS** | P1: cascade resolved |
| tier-c-16 | FAIL | **PASS** | P1: cascade resolved |

### Scenarios that REGRESSED (PASS→FAIL)
**None.** All 28 iter-2 PASS scenarios are PASS in iter-3. ✓

### Scenarios that changed status (non-regression)
| Scenario | Iter-2 | Iter-3 | Note |
|---|---|---|---|
| tier-c-32 | SKIP | **FAIL** | Now executable; sidecar-sigkill scenario newly active |

### Scenarios still FAILing (not improved by iter-3 fixes)
| Scenario | Root cause | Classification |
|---|---|---|
| 06 | daemon no auto-respawn | ENV-LIMIT |
| 08 | kill_rc=1 respawn_ok=0 (moved to chaos-at-end; still ENV-LIMIT) | ENV-LIMIT candidate |
| 18 | dup_rejected=0 (real auth bug unmasked by cascade removal) | System bug |
| 19 | supervisor-gap | Known persistent |
| 24 | SQLite contention | Known persistent |
| 27 | rc_a=1 rc_b=1 (real concurrency bug unmasked) | System bug |
| 31 | respawn_ok=0 (P2 cleanup trap added; body still ENV-LIMIT) | ENV-LIMIT |
| 32 | kill_rc=1 orphan_post=1 (newly executable) | System/ENV |
| 33 | DB auto-recreate (same as iter-2) | System bug |
| 36 | no sudo (fs-readonly mount fails) | ENV-LIMIT |
| 37 | respawn_ok=0 (P2 cleanup trap added; body still ENV-LIMIT) | ENV-LIMIT |

---

## §5 — AUTO-SETTLE criteria evaluation

| Criterion | Target | Actual | Status |
|---|---|---|---|
| 1. PASS rate excl-ENV (06/31/36/37) | ≥86% | 79.5% (31/39) | ❌ NOT MET |
| 2. Zero regressions (iter-2-PASS → iter-3-FAIL) | 0 | 0 | ✅ MET |
| 3. Zero CRITICAL findings sustained | 0 | 0 (FINDING-1 = LOW) | ✅ MET |
| 4. ENV-LIMIT cluster (06/31/36/37) classified as Kyle-ack harness-gap | classified | respawn_ok=0 / no-sudo evidence | ✅ MET |

**AUTO-SETTLE decision: ESCALATION REQUIRED**

Criterion 1 missed by 6.5pp (79.5% vs 86% target).

**Root cause of criterion 1 miss:**
- Expected improvement: +5 PASS (scenarios 09/10/16/18/27 via P1 cascade removal)
- Actual improvement: +3 PASS (09/10/16 only)
- 18 and 27 still FAIL: P1 unmasked real bugs previously hidden by cascade. These require targeted fixes (P5/P6).

---

## §6 — Cross-cutting observations

1. **P1 cascade resolution CONFIRMED:** 09/10/16 all PASS in iter-3 after 08 moved to chaos-at-end. P1 fix is correct and effective.
2. **P2 cleanup traps CONFIRMED:** 31/37 no longer cascade to downstream scenarios. P2 fixed the spillover but not the ENV-LIMIT in the tests themselves.
3. **tier-c-18 root cause unmasked:** dup_rejected=0 is a real auth-layer bug (duplicate Aletheia key bootstrap not properly rejected). Was hidden by cascade in iter-1/iter-2.
4. **tier-c-27 root cause confirmed:** Both mints consistently fail in break-glass-mint-race (rc_a=1 rc_b=1). Pattern: concurrency lock or state inconsistency prevents even one mint succeeding.
5. **tier-c-32 newly executable:** Was SKIP in iter-2 ("No active agents"); now active in iter-3 chaos block. kill_rc=1 orphan_post=1 suggests sidecar kill failure or cleanup gap.
6. **tier-c-08 ENV-LIMIT confirmed:** Moved to chaos-at-end per P1. Still FAIL with respawn_ok=0 pattern. Candidate for explicit ENV-LIMIT cluster expansion (currently 06/31/36/37; 08 matches same pattern).
7. **LC-T21 holds:** tier-c-51 PASS confirms zero-key auth gate properly rejects (LC-T21 doctrine validated iter-3).
8. **FINDING-1 unchanged:** tier-c-21 LOW/STAMP — design decision per CEO §4 Decision-4.

---

## §7 — Recommended iter-4 fix queue

| Priority | Fix | Scenarios Affected | Expected Delta |
|---|---|---|---|
| P5-iter4 | Fix dup_rejected logic in Aletheia key bootstrap | 18 | +1 PASS |
| P6-iter4 | Fix break-glass-mint-race (ensure one of N concurrent mints succeeds) | 27 | +1 PASS |
| P7-iter4 | Investigate + fix tier-c-32 sidecar-sigkill (kill_rc=1 orphan_post=1) | 32 | +1 PASS |
| P8-iter4 | Explicit ENV-LIMIT cluster expansion: add 08 to Kyle-ack harness-gap list | 08 | +0 PASS (classification fix) |

**Projected iter-4 PASS rate excl-ENV (adding 08 to cluster):**
If P5+P6+P7 land: 31+3 = 34 PASS, excl-ENV cluster = 06/08/31/36/37 (5), exec = 43-5 = 38
34/38 = **89.5%** → meets 86% criterion.

---

## §8 — Banking candidates (HYPOTHESES per Iter-N §13 DOCTRINE)

### LC-T26 CANDIDATE (n=1):
tier-c-08 at chaos-at-end position still fails with ENV-LIMIT pattern (respawn_ok=0). Suggests ENV-LIMIT cluster definition should be expanded to include all `respawn_ok=0` scenarios regardless of name-heuristic classification.

### LC-T27 CANDIDATE (n=1):
P1 cascade removal can UNMASK pre-existing bugs in scenarios downstream of the removed chaos source. iter-3 demonstrates this: 18 and 27 reveal real bugs that were hidden by the cascade. Downstream scenarios that remain FAIL after cascade removal should be analyzed for independent root causes before assuming cascade persistence.

---

— tier-c-iter-3-driver-w1, 2026-05-23 ~14:05Z CDT
🔴 TIER C ITER-3 COMPLETE — 31/43 PASS (72.1%) — Zero CRITICAL findings — Zero regressions — ITER-4 REQUIRED (P5: tier-c-18 dup_rejected; P6: tier-c-27 mint-race; P7: tier-c-32 sidecar-sigkill)
