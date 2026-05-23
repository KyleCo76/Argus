# Tier C Iter-3 Driver Worker Brief

**Worker name:** `tier-c-iter-3-driver-w1`
**Class:** sonnet 4.6 driver (analog to iter-2 driver `tier-c-iter-2-driver-w1`)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-3 fix-queue + iter-3 driver authorize + **settled-with-ENV-EXCEPTION PRE-AUTHORIZED** (`comms/2026-05-23-ceo5-section-13-retrospective-iter-3-fix-queue-driver-authorize-settled-prep.md` §3-§4; 18:30Z)
**Predecessor:** iter-3 fix-queue worker §13 (commit 97716e8 livetest); iter-2 driver Phase D (28P baseline)
**Mission:** Re-execute Tier C 54 scenarios against iter-3 fix-queue LANDED state. Project ≥33/42 raw + ≥86.8% excl-ENV. **Tier C SETTLED on this verdict if 4 auto-settle criteria met** (PM-Argus surfaces settled relay direct; no further CEO §13 cycle needed).

---

## §0 — Identity + iter-3 vs iter-2 delta

**Worker identity:** sonnet 4.6 driver class; PM-Argus child; entry_scope=pm-argus + agent_id=tier-c-iter-3-driver-w1

**Iter-3 DELTA vs iter-2 (executes against iter-3 fix-queue landings):**
- **P1 LC-T22 EXTENSION LANDED (97716e8):** tier-c-08 now in chaos-at-end block (between 06 and 31). Execute in NEW manifest order.
- **P2 cleanup() traps LANDED:** 31/37 cleanup() restart daemon via livetest-daemon-start.sh
- **All iter-1 + iter-2 P-fix landings ACTIVE:** LC-T21 auth gate (P1 iter-1); SQL schema fixes (P3 iter-1; tier-c-14/28); cross-pm-probe setup (P4 iter-1; tier-c-41-44); chaos-at-end iter-1 P2 (06/31/32/33/36/37)
- **P3/P4 of iter-3 BRIEF cascade-resolved-by-P1** (iter-3 fix-queue worker discovered): tier-c-27 + tier-c-18 should PASS in iter-3 due to daemon-alive-when-they-run

**Iter-2 reference brief** (execution shape): `comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md` (read for execution shape; iter-3 differs only in P1+P2 landings).

---

## §1 — Pre-flight (8 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl._auth"` (P1 LC-T21 module from iter-1 fix-queue still imports)
1.2 `which argus-ctl tmux`
1.3 **P1 LC-T22 EXTENSION verification:** `grep '^tier-c-' /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt | tail -7 | grep -cE "tier-c-(06|08|31|32|33|36|37)"` (expect 7; all daemon-chaos at end + tier-c-08 NEW)
1.4 **P2 cleanup traps present:** `grep -l "livetest-daemon-start.sh" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-31*.sh /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-37*.sh | wc -l` (expect 2)
1.5 **54 scripts present:** `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh | wc -l` (expect 54)
1.6 **Daemon health + Aletheia keyfile:** daemon running + `[ "$(stat -c '%a' ~/.aletheia/keys/tier-c-iter-3-driver-w1.key)" = "600" ]`
1.7 **Cross-pm-probe operational (env.sh sourced):** `( source $LIVETEST_DIR/env.sh && python3 $LIVETEST_DIR/bin/cross-pm-api-probe.py setup ) > /dev/null 2>&1` (expect RC=0)
1.8 **Iter-2 baseline readable + 97716e8 commit present:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md ]` + `cd /home/claude/Projects/argus-v2-livetest && git log --oneline -5 | grep -q 97716e8`

**Fail-fast:** write `tier-c-iter-3-driver-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + STOP + Hermes ESCALATION.

---

## §2 — Aletheia bootstrap (LC-T14 doctrine)

Read keyfile CONTENT at `~/.aletheia/keys/tier-c-iter-3-driver-w1.key` + pass content as `mcp__aletheia__claim(key=<content>)`. NEVER pass path. NEVER quote key bytes (A5 SEALED).

Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0 fallback).

---

## §3 — Phase B: test-CEO disposition + iter-3 directive

Per iter-2 driver brief §3 (read for full shape). Summary:
- RE-USE livetest-ceo if exists + idle + ctx<70%
- Else fresh-spawn via `/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh`

Iter-3 directive:
```
ITER-3 DIRECTIVE: execute 54 Tier C scenarios per MANIFEST.txt (NEW order; tier-c-08 now in chaos-at-end block alongside 06/31/32/33/36/37 at positions 48-54). LIVETEST_ALETHEIA_KEY required for argus-ctl calls — use /home/claude/.aletheia/keys/tier-c-iter-3-driver-w1.key. Stream verdicts to scenarios/tier-c/results/. Write ITER-3-SUMMARY.md when complete. Commit to argus-v2-livetest repo. ~80-120min ETA.
```

Phase B state doc + STATUS_REPORT.

---

## §4 — Phase C: monitoring (per iter-2 driver brief §4)

Cadence 15-20min. Stall threshold 15min. Direct-execute fallback discipline preserved per **driver autonomy DOCTRINE n=2** (`feedback_agent_cannot_self_progress_explicit_enter_required` — IDLE-only Enter discipline).

**Key monitoring observations (banked from iter-1 + iter-2):**
- Daemon-lifecycle chaos at positions 48-54 will kill daemon — P2 cleanup() restart traps should handle 31/37 recovery; 06/36/37 ENV-LIMIT FAILs expected
- livetest-ceo may EXIT unexpectedly mid-chaos-batch (iter-1 evidence at scenario 34) — if observed, AUTONOMOUSLY: (a) restart daemon if down; (b) run remaining scenarios DIRECTLY via bash; (c) STATUS_REPORT to pm-argus
- Pre-compact state doc at clean boundary if ctx >70% (banked discipline)

---

## §5 — Phase D: verdict matrix + iter-2 → iter-3 delta

Write `tier-c-iter-3-driver-w1/tier-c-iter-3-results.md` with:
- §0 identity + timestamps
- §1 verdict summary (PASS/FAIL/SKIP/FINDING/total; PASS rate excl-ENV)
- §2 per-scenario verdict matrix (54 rows; iter-1 → iter-2 → iter-3 deltas)
- §3 findings inventory (CRITICAL findings; should be zero per CEO §4 target)
- §4 iter-2 → iter-3 delta analysis (FIXED scenarios attributable to P1/P2; REGRESSED scenarios; STILL-FAILing)
- §5 **AUTO-SETTLE CRITERIA CHECK (per CEO §4):**
  - Criterion 1: PASS rate excl-ENV ≥86%
  - Criterion 2: Zero regressions (no iter-2-PASS → iter-3-FAIL transitions)
  - Criterion 3: Zero CRITICAL findings sustained
  - Criterion 4: ENV-LIMIT cluster (06/31/36/37) properly classified as Kyle-ack harness-gap
- §6 cross-cutting observations
- §7 banking observation candidates (LC-T26+LC-T27 evidence if surfaces; new candidates if discovered)
- §8 §13 STATUS_REPORT recommendation (SETTLED if all 4 criteria met; OR ESCALATION request if any missed)

---

## §6 — §13 surface (with CEO PRE-AUTHORIZED settled path)

**CEO §13 STAMP iter-3 fix-queue 18:30Z §4 PRE-AUTHORIZED settled-with-ENV-EXCEPTION at iter-3 driver §13 if all 4 criteria met.**

### §6.1 IF ALL 4 AUTO-SETTLE CRITERIA MET (expected per projection)
**Driver action:** STATUS_REPORT to pm-argus: "iter-3 SETTLED-CANDIDATE; all 4 criteria MET; ready for PM-Argus settled relay to CEO + Kyle Discord ack."

**PM-Argus action:** surface settled relay directly to CEO + Kyle Discord ack. NO further CEO §13 review cycle needed.

### §6.2 IF ANY CRITERION MISSED (escalation path)
**Driver action:** STATUS_REPORT to pm-argus: "iter-3 ESCALATION REQUIRED; criterion <N> missed; <details>."

**PM-Argus action:** author §13 elevation to CEO #5 (full review cycle). CEO decides settled-with-different-classification OR iter-4 OR alternative.

### §6.3 IF NEW CRITICAL FINDING DISCOVERED (independent of criteria)
**Driver action:** IMMEDIATE STATUS_REPORT with FINDING details. PM-Argus authors emergency §13 elevation.

---

## §7 — Sealed disciplines (carries; ALL banked DOCTRINEs apply per worker-self-applies DOCTRINE n=3)

Brief author cites by name; **trust worker to self-apply** per `feedback_worker_self_applies_banked_doctrines_doctrine.md` (CEO PROMOTED 18:30Z):

- **A5 SEALED:** NEVER capture/log/print key bytes/hash/hex anywhere
- **LC-T1:** ABSOLUTE paths throughout
- **LC-T14:** Aletheia content-claim (read keyfile content + claim)
- **LC-T21:** auth gate (already landed P1 iter-1; iter-3 USES gate with valid key)
- **LC-T22 + EXTENSION:** semantic daemon-kill classification (P1 iter-3 landed; verify execution honors NEW order)
- **LC-T23 PATTERN-tier:** test script SQL schema drift pre-flight (defensive carrier; iter-3 has no new SQL scripts)
- **LC-PR-A n=12:** PR-A direct-commit + -o flag (driver class does NOT directly commit fixes; if surfaces NEW finding requiring same-cycle fix, escalate to PM-Argus first)
- **Iter-N §13 HYPOTHESES DOCTRINE n=4:** investigation authority — if scenario FAIL has root cause different from iter-2 diagnosis, INVESTIGATE + document
- **Sonnet 4.6 substantive-fix velocity DOCTRINE n=6:** driver-class ETA ~80min wall-clock (execution-dominated; NOT subject to 0.10-0.15x substantive-fix multiplier)
- **Driver autonomy DOCTRINE n=2:** preserve direct-execute fallback pattern (test-CEO exit → autonomous continuation)
- **PARENT-class IDLE-only refinement (n=4):** explicit-Enter ONLY at idle; do not interrupt active spinner
- **Worker post-§13 explicit-exit (DOCTRINE n=8+):** send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed

---

## §8 — Timeline + budget

**Estimated scope:** 54 scenarios re-execution + verdict aggregation + iter-2 → iter-3 delta.

**Estimated time:** ~80min wall-clock per sonnet velocity DOCTRINE n=6 (driver-class execution-dominated).

**Phase breakdown:**
- Pre-flight + Aletheia bootstrap: 5-10min
- Phase B disposition + directive: 10-15min
- Phase C monitoring (15-20min cadence × 5-7 cycles): ~60-90min livetest execution
- Phase D verdict aggregation + auto-settle criteria check: 15-25min
- §13 STATUS_REPORT + exit: 5min

**Ctx budget:** target <70%; state-doc at clean boundary if >70%. **/compact in input buffer hangs render layer** per `feedback_cc_tui_compact_render_hang_fleetwide` — workaround: write state-doc THEN compact, expect render hang, OS-kill+respawn --resume if hang sustained.

**Stall threshold:** 30min without check-in progress = self-state-doc + Hermes ESCALATION.

---

## §9 — References

### §9.1 Inputs (read AS NEEDED)
- Iter-2 driver brief (execution shape): `comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md`
- Iter-2 driver Phase D (baseline for comparison): `tier-c-iter-2-driver-w1/tier-c-iter-2-results.md`
- Iter-3 fix-queue results: `tier-c-iter-3-fix-queue-w1/fix-queue-results.md`
- CEO #5 §13 STAMP iter-3 fix-queue + iter-3 driver auth + auto-settle pre-position: `comms/2026-05-23-ceo5-section-13-retrospective-iter-3-fix-queue-driver-authorize-settled-prep.md`
- My iter-3 fix-queue §13 elevation: `comms/2026-05-23-pm-argus-tier-c-iter-3-fix-queue-section-13-elevation-to-ceo.md`
- MANIFEST.txt (NEW order with tier-c-08 at end): `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`
- 54 scripts at: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh`

### §9.2 Driver artifacts
- Workdir: `/home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/`
- Aletheia key: `~/.aletheia/keys/tier-c-iter-3-driver-w1.key`
- Launch script: `launch-tier-c-iter-3-driver-w1.sh`

### §9.3 Commits gating iter-3
- argus 57cab0b (iter-1 P1+P3-argus LC-T21 auth gate)
- livetest 7c85191 (iter-1 P2+P3+P4)
- livetest 97716e8 (iter-3 P1+P2 LC-T22 EXTENSION + cleanup traps)
- argus 27452d9 (iter-3 fix-queue worker brief + launch)
- argus c9e58b1 (my iter-3 fix-queue §13 elevation)

---

— pm-argus, 2026-05-23 ~18:35Z (Tier C iter-3 driver brief; sonnet 4.6; auto-settle PRE-AUTHORIZED at 4 criteria; ETA ~80min; Tier C SETTLE candidate within reach)

🟡 ITER-3 DRIVER BRIEF READY — sonnet 4.6 driver — 54 scenarios re-execute — AUTO-SETTLE pre-position with 4 criteria — Tier C SETTLE expected within ~80min
