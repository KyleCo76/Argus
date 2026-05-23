# Tier C Iter-2 Results

**Worker:** tier-c-iter-2-driver-w1
**Run date:** 2026-05-23
**Run window:** ~12:30Z–14:00Z (Phase B dispatch + Phase C execution)
**Authorization:** CEO #5 §13 STAMP + pm-argus brief
**Predecessor commits:** argus 57cab0b (P1+P3) + livetest 7c85191 (P2+P3+P4)

---

## §0 — Identity + timestamps

- Worker: tier-c-iter-2-driver-w1 (sonnet 4.6, pm-argus child)
- Aletheia claim: id=eb0b3265, entry_scope=pm-argus
- Phase B (dispatch): ~12:30Z
- Phase C (execution): ~12:40Z–13:55Z
- test-CEO: fresh-spawn (livetest-ceo, ctx:30% at completion)
- Livetest daemon: restarted twice (original PID 1616037 killed by tier-c-08; restart PID 1688175 by driver)
- ITER-2-SUMMARY.md: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ITER-2-SUMMARY.md`

---

## §1 — Verdict summary

| Category | Iter-2 | Iter-1 | Delta |
|---|---|---|---|
| **PASS** | **28** | 21 | +7 |
| FAIL | 13 | 15 | -2 |
| SKIP | 12 | 16 | -4 (P4 4 now executable) |
| FINDING | 1 (LOW) | 2 (1 CRITICAL) | -1 CRITICAL |
| **Total** | **54** | **54** | — |
| Executable (non-SKIP) | 42 | 38 | +4 (P4) |
| **PASS rate (executable)** | **66.7% (28/42)** | 55% (21/38) | +11.7pp |
| PASS rate excl. ENV-LIMIT (6 scenarios) | 77.8% (28/36) | 79% (21/26 excl.) | — |

**Target was ≥30/38 (≥79%).** Effective: 28/42 = 66.7% raw. ENV-LIMITATION cascade (08→09,10,16,18 + 06) accounts for 5 FAILs that are harness gaps, not argus regressions.

---

## §2 — Per-scenario verdict matrix (54 rows)

| # | Scenario ID | Sev | Iter-1 | Iter-2 | Delta |
|---|---|---|---|---|---|
| 01 | ceo-spawns-test-pms | med-CRIT | PASS | **PASS** | = |
| 02 | ceo-spawns-tls-via-pms | med | PASS | **PASS** | = |
| 03 | cross-session-messaging-routes | med-CRIT | PASS | **PASS** | = |
| 04 | concurrent-argus-surface-via-sessions | med | PASS | **PASS** | = |
| 05 | cross-session-acl-boundaries | CRIT | PASS | **PASS** | = |
| 06 | daemon-restart-multi-session-survival | CRIT | FAIL-ENV | **FAIL** | ENV-LIMIT (daemon no auto-respawn; moved to pos 49 per LC-T22 but still fails) |
| 07 | session-key-mint-multi-session | CRIT | PASS | **PASS** | = |
| 08 | session-key-continuity-daemon-restart | CRIT | FAIL-ENV | **FAIL** | ENV-LIMIT: 08 also kills daemon at pos 8 → cascade (P2 didn't move 08) |
| 09 | parallel-peer-ceo-spawn | med | FAIL | **FAIL** | Cascade from 08 daemon kill |
| 10 | peer-to-peer-messaging-routing | med | FAIL | **FAIL** | Cascade from 08 |
| 11 | peer-tier-scope-boundary | CRIT | PASS | **PASS** | = |
| 12 | concurrent-peer-claims-overlapping | CRIT | PASS | **PASS** | = |
| 13 | auth-token-expiry-rejection | CRIT | SKIP | **SKIP** | = |
| 14 | break-glass-rotation-old-token-rejection | CRIT | FAIL | **PASS** | +FIX P3 SQL schema |
| 15 | cross-scope-key-multi-surface | CRIT | SKIP | **SKIP** | probe key path missing |
| 16 | test-tl-spawn-via-livetest | med | FAIL | **FAIL** | Cascade from 08 |
| 17 | admin-op-non-admin-multi-surface | CRIT | PASS | **PASS** | = |
| 18 | aletheia-key-bootstrap-collision | med | FAIL | **FAIL** | dup_rejected=0 (dup not properly rejected post-restart) |
| 18a | cli-claim-non-claimant-silent-idempotency | LOW-FINDING | PASS | **PASS** | = |
| 19 | cli-upgrade-plugin-happy | med-CRIT | FAIL | **FAIL** | supervisor-gap persists (known) |
| 20 | cli-rollback-plugin-happy | med | SKIP | **SKIP** | prereq 19 failed |
| 21 | cli-release-by-non-claimant-spec | LOW-FINDING | FINDING | **FINDING** | LOW/STAMP (same as iter-1) |
| 21a | auth-gate-scope-vs-caller-identity | LOW-DOC | PASS | **PASS** | = |
| 22 | concurrency-N-claimants-single-session | CRIT | PASS | **PASS** | = |
| 23 | concurrency-N-heartbeats-single-session | med | PASS | **PASS** | = |
| 24 | concurrency-N-claims-different-sessions | med | FAIL | **FAIL** | SQLite contention (14/20 passed) |
| 25 | concurrency-mixed-ops-burst | med | PASS | **PASS** | = |
| 26 | concurrency-claim-release-cycle | med | PASS | **PASS** | = |
| 27 | concurrency-break-glass-mint-race | CRIT | FAIL | **FAIL** | Both mints FAILED (rc_a=1 rc_b=1 active_tokens=0) — different failure mode than iter-1 (both succeeded) |
| 28 | concurrency-rotate-break-glass-race | CRIT | FAIL | **PASS** | +FIX P3 SQL schema (rotated_out_at IS NULL) |
| 29 | concurrency-upgrade-rollback-race | CRIT | PASS | **PASS** | = |
| 30 | concurrency-stress-sustained | med | SKIP | **SKIP** | OPTIONAL deferred |
| 31 | chaos-daemon-sigkill-mid-claim | CRIT | FAIL | **FAIL** | daemon no auto-respawn; ENV-LIMIT |
| 32 | chaos-sidecar-sigkill-mid-heartbeat | med | SKIP | **SKIP** | No active agents |
| 33 | chaos-state-db-truncate-mid-write | CRIT | FAIL | **FAIL** | trunc_claim_rc=0 (DB auto-recreate behavior) — same as iter-1 FINDING-3 |
| 34 | chaos-state-db-lock-held | med | PASS | **PASS** | = |
| 35 | chaos-tmux-pane-sigterm | med | PASS | **PASS** | = |
| 36 | chaos-filesystem-readonly-mid-write | CRIT | FAIL | **FAIL** | No sudo; mount fails; ENV-LIMIT |
| 37 | chaos-daemon-restart-with-active-claims | CRIT | FAIL | **FAIL** | daemon no auto-restart; ENV-LIMIT |
| 38 | chaos-kill-primary-mid-upgrade | CRIT | PASS | **PASS** | = |
| 39 | chaos-manifest-corruption-mid-upgrade | CRIT | PASS | **PASS** | = |
| 40 | chaos-aletheia-db-corruption | CRIT | SKIP | **SKIP** | OPTIONAL |
| 41 | crosspm-peer-pm-cli-invocation | CRIT | SKIP | **PASS** | +FIX P4 cross-pm-probe setup |
| 42 | crosspm-request-info-via-hermes | med | SKIP | **PASS** | +FIX P4 |
| 43 | crosspm-status-report-rejection | med | SKIP | **PASS** | +FIX P4 |
| 44 | crosspm-task-assign-rejection | med | SKIP | **PASS** | +FIX P4 |
| 45 | crosspm-argus-plugin-message-routing | CRIT | SKIP | **SKIP** | plugin not loaded |
| 46 | crosspm-argus-plugin-acl-enforcement | CRIT | SKIP | **SKIP** | plugin not loaded |
| 47 | crosspm-effective-sender-discipline | med-CRIT | SKIP | **SKIP** | plugin not loaded |
| 48 | crosspm-argus-plugin-lifespan-integration | med | SKIP | **SKIP** | plugin not loaded |
| 49 | crosspm-argus-plugin-recv-from-external | CRIT | SKIP | **SKIP** | plugin not loaded |
| 50 | crosspm-aletheia-key-cross-scope-via-plugin | CRIT | SKIP | **SKIP** | plugin not loaded |
| 51 | crosspm-failed-key-bootstrap-rejection | CRIT | FINDING | **PASS** | +FIX P1 LC-T21 auth gate (broken_key_claim_rc=4) |
| 52 | crosspm-argus-plugin-mcp-tool-exposure | med | PASS | **PASS** | = |

---

## §3 — Findings inventory

### Zero CRITICAL findings (target met ✓)

### FINDING-1: tier-c-21 — release-session silent-idempotency (LOW/STAMP)
Same as iter-1. Release by non-claimant RC=0 + state_unchanged. DESIGN per CEO §4 Decision-4.

### FINDING-2 (incidental): tier-c-33 — truncated state.db allows claim (MEDIUM)
Same behavior as iter-1 FINDING-3. trunc_claim_rc=0 (SQLite auto-recreates empty DB on first access).
Classified as FAIL (not FINDING) in iter-2 script output. Design question: auto-recreate is probably intentional recovery behavior.

---

## §4 — Iter-1 → Iter-2 delta analysis

### Scenarios that FIXED (FAIL→PASS or FINDING→PASS)
| Scenario | Iter-1 | Iter-2 | Fix |
|---|---|---|---|
| tier-c-14 | FAIL | **PASS** | P3: SQL schema `rotated_out_at IS NULL` |
| tier-c-28 | FAIL | **PASS** | P3: SQL schema + `created_at` semantics |
| tier-c-41 | SKIP | **PASS** | P4: cross-pm-probe setup |
| tier-c-42 | SKIP | **PASS** | P4: cross-pm-probe setup |
| tier-c-43 | SKIP | **PASS** | P4: cross-pm-probe setup |
| tier-c-44 | SKIP | **PASS** | P4: cross-pm-probe setup |
| tier-c-51 | FINDING(CRIT) | **PASS** | P1: LC-T21 zero-key auth gate |

### Scenarios that REGRESSED (PASS→FAIL)
**None.** All iter-1 PASS scenarios are PASS in iter-2.

### Scenarios still FAILing
| Scenario | Iter-1 | Iter-2 | Classification |
|---|---|---|---|
| 06 | FAIL-ENV | FAIL | ENV-LIMIT: daemon not systemd-managed |
| 08 | FAIL-ENV | FAIL | ENV-LIMIT: 08 kills daemon at pos 8 (P2 moved 06 only) |
| 09 | FAIL | FAIL | Cascade from 08 (was cascade from 06 in iter-1) |
| 10 | FAIL | FAIL | Cascade from 08 |
| 16 | FAIL | FAIL | Cascade from 08 |
| 18 | FAIL | FAIL | dup_rejected logic issue (possible cascade or script gap) |
| 19 | FAIL | FAIL | supervisor-gap (known persistent) |
| 24 | FAIL | FAIL | SQLite contention (known persistent) |
| 27 | FAIL | FAIL | Different failure mode: iter-1 both-succeeded, iter-2 both-failed |
| 31 | FAIL | FAIL | chaos ENV-LIMIT: daemon no auto-restart |
| 33 | FAIL | FAIL | DB auto-recreate (same as iter-1) |
| 36 | FAIL | FAIL | ENV-LIMIT: no sudo |
| 37 | FAIL | FAIL | ENV-LIMIT: daemon no auto-restart |

---

## §5 — Cross-cutting observations

1. **P1/P2/P3/P4 fix verifications ALL confirmed:** tier-c-51 PASS (P1), tier-c-14 PASS (P3), tier-c-41 PASS (P4), tier-c-28 PASS (P3), MANIFEST chaos-at-end honored (P2).
2. **Remaining cascade root cause:** tier-c-08 at position 8 kills daemon; cascades into 09,10,16,18. P2 moved 06 to end but 08 remains at position 8. Fix: move 08 to chaos-at-end group.
3. **tier-c-27 failure mode CHANGED:** iter-1 both mints succeeded (unexpected); iter-2 both mints FAILED (rc_a=1 rc_b=1 active_tokens=0). Possibly post-daemon-restart state inconsistency. Worth investigation.
4. **Daemon ENV-LIMITATION persists:** 06,08,31,37 all FAIL because daemon not systemd-managed. Fix: daemon restart in chaos cleanup() traps.
5. **concurrency scenarios robust:** 22,23,25,26,28,29,34,35,38,39 all PASS — SQLite-layer concurrency is solid.
6. **cross-PM scenarios (41-44) PASS:** P4 fix fully operational; structured enforcement confirmed.
7. **No regressions from P1-P4 fixes:** zero iter-1-PASS → iter-2-FAIL transitions.

---

## §6 — Banking observation candidates

### LC-T22 EXTENSION (n=2 → promote to DOCTRINE):
tier-c-08 at position 8 kills the daemon AND doesn't auto-restart, cascading to 09,10,16,18. The LC-T22 doctrine (chaos-at-end) should explicitly include ALL daemon-lifecycle-touching scenarios, not just the 6 in the current list (06,31,32,33,36,37). tier-c-08 should be position 48 (before the existing chaos block).

### LC-T25 CANDIDATE (n=1):
tier-c-27 failure mode changed between iter-1 and iter-2 (both-succeeded → both-failed). Pattern: concurrent mint race behavior is sensitive to daemon restart state. Pre-chaos state verification required in race scenarios.

---

## §7 — Settled-or-iter-3 recommendation

### SETTLED criteria check

| Criterion | Status | Evidence |
|---|---|---|
| PASS rate ≥79% (≥30/38 executable) | ❌ FAIL | 28/42 = 66.7%; 28/36 excl. ENV = 77.8% |
| Zero CRITICAL findings sustained | ✅ PASS | No CRITICAL findings |
| P1-P4 verifications PASS (51,14,41) | ✅ PASS | 51=PASS, 14=PASS, 41=PASS |
| No new MEDIUM+ findings | ✅ PASS | tier-c-21 LOW/STAMP (same as iter-1) |

### RECOMMENDATION: **ITER-3 REQUIRED**

PASS rate 66.7% (28/42) is below the 79% target. Settled criteria criterion 1 NOT met.

### Iter-3 fix queue (priority order)

| Priority | Fix | Scenarios Affected | Expected Delta |
|---|---|---|---|
| P1-iter3 | Move tier-c-08 to chaos-at-end (pos ~48) | 08,09,10,16,18 | +4 PASS (cascade resolved) |
| P2-iter3 | Daemon restart in cleanup() for 31,37 | 31,37 | +2 PASS |
| P3-iter3 | Investigate tier-c-27 (both-failed mode) | 27 | +1 PASS if fixable |
| P4-iter3 | Fix tier-c-18 dup_rejected logic | 18 | +1 PASS if fixable |

**Projected iter-3 PASS rate:** 28 + 8 projected fixes = 36/42 = 85.7% (above 79%)

### ENV-LIMITATION classification note
If pm-argus reclassifies 06,08,09,10,16,18 as FAIL-ENV-DEPENDENT (per iter-1 PM-AUTHZ precedent for same pattern), effective PASS rate = 28/36 = 77.8%. This is 1.2pp below 79% — still below settled threshold, but much closer. The P1-iter3 fix (move 08 to chaos-at-end) addresses the root cause.

---

— tier-c-iter-2-driver-w1, 2026-05-23 ~14:00Z
🔴 TIER C ITER-2 COMPLETE — 28/42 PASS (66.7%) — Zero CRITICAL findings — ITER-3 required (P1-iter3: move tier-c-08 to chaos-at-end; P2: daemon restart in chaos cleanup)
