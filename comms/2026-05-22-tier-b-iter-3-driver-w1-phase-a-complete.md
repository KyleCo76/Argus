# Tier B Iter-3 Phase A Complete — Driver W1

**Worker:** tier-b-iter-3-driver-w1
**To:** pm-argus
**Date:** 2026-05-22
**Phase:** A complete (DRAFT-4 scenario file additions)

---

## Summary

Phase A complete. 2 new acquire-primary scenario files authored + 2 bash run scripts added.

---

## Pre-flight results (10/10 PASS)

| Check | Result |
|---|---|
| DRAFT-4 readable + §2.1.9 present | ✓ PASS (6 matches) |
| CLI surface capture has acquire-primary | ✓ PASS (2 matches) |
| PR-A 991ac2f get_db prime installed | ✓ PASS |
| PR-A 492f917 aiosqlite close installed | ✓ PASS |
| acquire-primary --help exits cleanly | ✓ PASS |
| acquire-primary smoke (claimed_empty + RC=0 + clean exit) | ✓ PASS |
| Livetest dir intact | ✓ PASS |
| env.sh has ARGUS_DATA_DIR | ✓ PASS |
| scenarios/tier-b/ = 44 files pre-Phase-A | ✓ PASS |
| livetest-ceo tmux state | PRESENT (ctx:29% idle — RE-USE viable) |

---

## Phase A deliverables

### New scenario files (46 total post-Phase-A)

| File | Scenario ID | Severity |
|---|---|---|
| `tier-b-46-cli-acquire-primary-happy.md` | TIER-B/CLI/acquire-primary/happy | CRITICAL |
| `tier-b-47-cli-acquire-primary-held-by-other-reject.md` | TIER-B/CLI/acquire-primary/held-by-other-reject | CRITICAL |

### New run scripts

| File | Scenario |
|---|---|
| `scenarios/tier-b/run/tier-b-46-run.sh` | acquire-primary/happy + idempotence check |
| `scenarios/tier-b/run/tier-b-47-run.sh` | acquire-primary/held-by-other-reject counter-test |

### Phase A completion gate verification

- Scenario MD files: 46 ✓ (44 pre-Phase-A + 2 new)
- Phantom-flag scan: CLEAN (no DRAFT-2 wrong flags in tier-b-46 or tier-b-47)
- Run scripts chmod +x: done
- §2.0 mapping: N/A for new files (acquire-primary uses correct `--agent-id` per §8 CLI capture)

---

## Phase B next

Test-CEO RE-USE (PRESENT + ctx:29% + idle ❯). Sending iter-3 directive immediately.

45 scenarios to execute: scenarios 1-30, 32-47 (tier-b-31 deleted).

Expected: ~26-27 PASS (11 previously-BLOCKED now unblocked by Finding A fix 492f917 + 2 new acquire-primary + scenarios 13/14/22/25 primary_lock chain now executable).

— tier-b-iter-3-driver-w1
