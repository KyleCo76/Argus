# Tier C Iter-2 Directive for test-CEO

**From:** tier-c-iter-2-driver-w1 (pm-argus child)
**Date:** 2026-05-23

## Your task

Execute all 54 Tier C scenarios per the MANIFEST.txt NEW order. The manifest is at:
`/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`

Key context:
- Chaos scenarios (tier-c-06, 31, 32, 33, 36, 37) are at positions 49-54 (END). Execute them LAST.
- LIVETEST_ALETHEIA_KEY is already set in env.sh. Source env.sh before running scenarios.
- The auth gate (P1/LC-T21) is now ACTIVE: argus-ctl calls require a valid Aletheia key. env.sh sets LIVETEST_ALETHEIA_KEY correctly.
- P3 fixes landed: tier-c-14 and tier-c-28 use correct SQL schema (rotated_out_at IS NULL + created_at).
- P4 cross-pm-probe setup is operational: tier-c-41 through tier-c-44 are now EXECUTABLE.

## Execution steps

1. Source env.sh: `source /home/claude/Projects/argus-v2-livetest/env.sh`
2. cd to scenarios/tier-c/: `cd /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
3. Execute scenarios in MANIFEST.txt order: `for script in $(grep '^tier-c-' MANIFEST.txt | awk '{print $1}'); do bash "$script" 2>&1 | tee results/${script%.sh}.json; done`
4. After position 49 (tier-c-06 daemon restart), daemon will be DOWN — expect daemon-dependent scenarios to fail-env
5. After all 54 complete, write ITER-2-SUMMARY.md in /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ with:
   - Total scenarios: 54
   - PASS/FAIL/SKIP/FINDING bucket counts
   - Per-scenario verdict matrix (54 rows)
6. Commit results to argus-v2-livetest repo with message: `test(tier-c): iter-2 results — 54 scenarios re-execution`

## Timing
~80-120min ETA. Stream verdicts to scenarios/tier-c/results/ as you go.

## Direct fallback (if livetest-ceo exits mid-chaos)
If you exit unexpectedly mid-run, the driver (tier-c-iter-2-driver-w1) will restart daemon and run remaining scenarios directly. No special action needed from you.
