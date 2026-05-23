# Tier C Iter-5 Driver — Pre-Compact State Doc

**Worker:** tier-c-iter-5-driver-w1
**Date:** 2026-05-23
**Written:** ~15:45Z CDT (ctx ~50%)
**Background task:** b470n1edm (iter-5 run, /tmp/iter-5-run.log)

---

## §0 — Current status

**Stage:** Phase C — execution RUNNING (background task b470n1edm)

**Early results (as of writing, 7/54 complete):**
- PASS=7, FAIL=0, SKIP=0, FINDING=0
- Scenarios 01–09 all PASSED (7 run, #8 running)
- P9 regression recovery CONFIRMED: 02, 03, 09 all PASS (were FAIL in iter-4)

---

## §1 — Key facts

- Aletheia claimed: id=9505ad8e, entry_scope=pm-argus
- Key: `bed81a79ea10dc77cc0b0ce75147dd323e529052a47c0de448a3ef68f3419326`
- Pre-flight: all 6 checks PASS
- Execution: direct-execute via run-iter-5.sh (test-CEO at ctx:77% — not used)
- Daemon: PID 2136162 (alive)
- LIVETEST_ALETHEIA_KEY: `/home/claude/.aletheia/keys/tier-c-iter-5-driver-w1.key`

---

## §2 — Execution approach

Used direct-execute (`bash scenarios/tier-c/run-iter-5.sh`) rather than test-CEO due to:
- test-CEO at ctx:77% (high compaction risk for 54-scenario run)
- Stale "apply P9 fix then re-run iter-5" prompt in test-CEO buffer
- Direct-execute is proven fallback (run-iter-4.sh pattern; Phase C fallback)

Background command: `bash scenarios/tier-c/run-iter-5.sh 2>&1 | tee /tmp/iter-5-run.log`
Log: `/tmp/iter-5-run.log`

---

## §3 — Expected outcomes (iter-5 fix projections)

| Scenario | Iter-4 | Expected iter-5 | Reason |
|---|---|---|---|
| 02 | FAIL | PASS | P9 stale-key fix |
| 03 | FAIL | PASS | P9 stale-key fix |
| 09 | FAIL | PASS | P9 stale-key fix |
| 10 | FAIL | PASS | P9 stale-key fix |
| 16 | FAIL | PASS | P9 stale-key fix |
| 32 | FAIL | PASS | P10 self-fixed by P9 |
| 14 | SKIP | PASS | P11 always-fresh BGT |

---

## §4 — AUTO-SETTLE criteria (to evaluate at Phase D)

1. PASS rate excl-ENV (06/08/31/36/37) ≥86% → naive 34/37=91.9%; realistic 80-87% (LC-T33)
2. Zero regressions (iter-4-PASS → iter-5-FAIL)
3. Zero CRITICAL findings sustained
4. ENV cluster (06/08/31/36/37) classified (all known ENV-LIMIT or persistent)
5. Root-cause documented for any miss

---

## §5 — If context compacts before tests complete

1. Check if background task b470n1edm is still running: `bash -c "read line < /tmp/claude-1000/-home-claude-Projects-kyle-projects-argus-tier-c-iter-5-driver-w1/79565659-a7ba-418a-ac0a-354a3cf1a4f9/tasks/b470n1edm.output"`
2. OR check log: `tail -30 /tmp/iter-5-run.log`
3. Wait for "=== FINAL RESULTS ===" in the log
4. Then proceed to Phase D: collect all verdict files from `scenarios/tier-c/results/`
5. Write `tier-c-iter-5-driver-w1/tier-c-iter-5-results.md`
6. Apply AUTO-SETTLE 5-criteria check
7. Send STATUS_REPORT to pm-argus via Hermes

---

## §6 — Iter-4 baseline (27 PASS)

Known PASS in iter-4: 01,04,05,07,11,12,17,18,18a,21,21a,22,23,25,26,27,28,29,34,35,38,39,41,42,43,44,51,52
Known FAIL in iter-4: 02,03,09,10,16,19,24,33 + ENV cluster 06,08,31,32,36,37
Known SKIP in iter-4: 13,15,20,30,40,45,46,47,48,49,50 (+ 14 DEGRADED PASS→SKIP)
FINDING: 21 (LOW/STAMP)

---

— tier-c-iter-5-driver-w1, 2026-05-23 ~15:45Z CDT
