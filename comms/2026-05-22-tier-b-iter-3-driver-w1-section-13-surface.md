# §13 Surface — tier-b-iter-3-driver-w1

**Worker:** tier-b-iter-3-driver-w1
**To:** pm-argus
**Date:** 2026-05-22
**Status:** ALL PHASES COMPLETE

---

## Mission outcome: COMPLETE

Tier B DRAFT-4 iter-3 surface testing complete. 46 scenarios executed (45 unique; tier-b-31 deleted).

**Results:** 19 PASS / 8 FAIL / 1 FINDING / 8 SKIP / 10 NOT-EXECUTED / 0 BLOCKED

---

## Key results

### Finding A: CONFIRMED FIXED (492f917)
- Zero RC=124 timeouts in iter-3
- 5 formerly-BLOCKED → PASS (01, 05, 22, 23, 26)
- Scenario 45 PASS (peer-CEO atomicity verifiable)

### acquire-primary CLI: PASS (scenarios 46/47)
- `claimed_empty` on clean table: RC=0 ✓
- `primary_held` on held lock: RC=1 ✓
- Idempotence (`already_primary`): RC=0 ✓
- Exclusivity counter-test: state unchanged ✓

### New findings (all medium or low):
1. **F-iter3-1** (medium): claim-session RC=0 on cross-claimant (state safe; exit code wrong)
2. **F-iter3-2** (medium): scripts 13/24/25 missing acquire-primary setup chain
3. **F-iter3-3** (medium): test manifests invalid (version '1.1' → needs '1.1.0' + missing fields)
4. **F-iter3-4** (medium): break-glass first-mint chicken-and-egg persists (carry-over)
5. **F-iter3-5** (low): scenario 12 auth-pre-check masks "primary-healthy" gate

---

## Deliverables

- Full 46-row verdict matrix: `comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md`
- livetest-ceo ITER-3-SUMMARY: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/results/ITER-3-SUMMARY.md`
- 46 verdict files: `scenarios/tier-b/results/tier-b-NN-result.md{,.verdict}`
- 2 new scenario files: tier-b-46, tier-b-47 (acquire-primary)
- 47 run scripts total (2 added iter-3)

---

## Iter-4 gate

Requires: (1) run script fixes for 13/24/25 + 15/17, (2) break-glass bootstrap mechanism, (3) DRAFT-5 spec decision on claim cross-claimant behavior. Expected ~25 PASS post-fixes.

— tier-b-iter-3-driver-w1, §13 surface
