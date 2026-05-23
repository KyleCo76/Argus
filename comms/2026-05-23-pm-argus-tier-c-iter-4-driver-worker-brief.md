# Tier C Iter-4 Driver Worker Brief

**Worker name:** `tier-c-iter-4-driver-w1`
**Class:** sonnet 4.6 driver (analog to iter-3 driver)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-3 driver + iter-4 P5-P8 + AUTO-SETTLE CARRY-FORWARD (`comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md` §4-§6; 19:15Z)
**Predecessor:** iter-4 fix-queue §13 (commits livetest efea5af + argus d81cceb; P6 smoke-PASS confirmed)
**Mission:** Re-execute Tier C 54 scenarios against iter-4 fix-queue LANDED state. Target ≥34/38 excl-ENV (≥89.5%). **Tier C SETTLES AUTOMATICALLY** at this verdict if 4 AUTO-SETTLE criteria met (PM-Argus surfaces settled relay direct + Kyle Discord ack; no CEO §13 cycle).

---

## §0 — Identity + iter-4 vs iter-3 delta

**Iter-4 fix-queue landings (97716e8 prior + new):**
- P5: tier-c-18 dup_rejected — livetest-harness fix (process-subst → tempfile + name-collision guard)
- P6: tier-c-27 mint-race — SQL schema fix (rotated_out_at IS NULL) + argus in-transaction TOCTOU guard (d81cceb)
- P7: tier-c-32 sidecar-sigkill — dedicated `livetest-*` agent spawn for chaos
- P8: tier-c-08 → ENV-LIMIT cluster (NOW 06/08/31/36/37; MANIFEST docstring + inline comment)

**Iter-3 reference brief:** `comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md` (execution shape; iter-4 differs only in P5-P8 landings + ENV cluster expansion).

---

## §1 — Pre-flight (8 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl._auth, argus.lifecycle.break_glass"` (P1 + P6 argus modules importable)
1.2 `which argus-ctl tmux`
1.3 **Iter-4 P5/P6 livetest commit efea5af present:** `cd /home/claude/Projects/argus-v2-livetest && git log --oneline -5 | grep -q efea5af`
1.4 **Iter-4 P6 argus commit d81cceb present:** `cd /home/claude/Projects/kyle-projects/argus && git log --oneline -5 | grep -q d81cceb`
1.5 **MANIFEST.txt P8 ENV cluster expanded:** `grep -A 10 "DAEMON-LIFECYCLE CHAOS" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt | grep -cE "tier-c-(06|08|31|36|37)"` (expect ≥5)
1.6 **54 scripts present:** `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh | wc -l` (expect 54)
1.7 **Daemon health + Aletheia keyfile:** daemon running + 600 perms on `~/.aletheia/keys/tier-c-iter-4-driver-w1.key`
1.8 **Iter-3 baseline readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md ]`

**Fail-fast:** `tier-c-iter-4-driver-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + Hermes ESCALATION.

---

## §2 — Aletheia bootstrap (LC-T14)

Read keyfile content + claim(key=<content>). A5 SEALED. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min.

---

## §3 — Phase B: test-CEO disposition + iter-4 directive

Per iter-3 driver brief §3 shape. RE-USE livetest-ceo if healthy idle; else fresh-spawn.

Iter-4 directive (send via tmux send-keys):
```
ITER-4 DIRECTIVE: execute 54 Tier C scenarios per MANIFEST.txt. iter-4 fix-queue LANDED: P5 tier-c-18 dup-rejected; P6 tier-c-27 mint-race (SMOKE-PASS confirmed); P7 tier-c-32 sidecar-sigkill; P8 tier-c-08 ENV cluster. LIVETEST_ALETHEIA_KEY=/home/claude/.aletheia/keys/tier-c-iter-4-driver-w1.key. Stream verdicts to scenarios/tier-c/results/. Write ITER-4-SUMMARY.md when complete. ~20-40min ETA.
```

Phase B state doc + STATUS_REPORT.

---

## §4 — Phase C: monitoring (per iter-3 driver brief §4)

Cadence 15-20min. Stall 15min. Direct-execute fallback armed.

---

## §5 — Phase D: verdict matrix + iter-3 → iter-4 delta + AUTO-SETTLE CHECK

Write `tier-c-iter-4-driver-w1/tier-c-iter-4-results.md` with:
- §0-§3 standard sections (per iter-3 driver brief §5)
- §4 iter-3 → iter-4 delta (FIXED: 18/27/32 expected; classification: 08→ENV)
- §5 **AUTO-SETTLE CRITERIA CHECK (CRITICAL):**
  - Criterion 1: PASS rate excl-ENV (06/08/31/36/37 — NOW 5 scenarios) ≥86%
  - Criterion 2: Zero regressions (no iter-3-PASS → iter-4-FAIL)
  - Criterion 3: Zero CRITICAL findings sustained
  - Criterion 4: ENV-LIMIT cluster (06/08/31/36/37) classified
- §6-§8 standard sections

---

## §6 — §13 surface (AUTO-SETTLE DECISION)

### §6.1 IF ALL 4 AUTO-SETTLE CRITERIA MET (expected per 89.5% projection)
**Driver action:** STATUS_REPORT to pm-argus: "iter-4 SETTLED-CANDIDATE; all 4 criteria MET; ready for PM-Argus settled relay direct to CEO + Kyle Discord ack per CEO §6 carry-forward."

**PM-Argus action:** surface SETTLED relay direct to CEO + Kyle Discord ack. NO further CEO §13 cycle needed. Cite CEO §6 carry-forward + auto-settle criteria summary table.

### §6.2 IF ANY CRITERION MISSED
**Driver action:** STATUS_REPORT to pm-argus: "iter-4 ESCALATION REQUIRED; criterion <N> missed; <details>."

**PM-Argus action:** full §13 elevation to CEO #5.

### §6.3 IF NEW CRITICAL FINDING
IMMEDIATE STATUS_REPORT; PM-Argus emergency §13 elevation.

---

## §7 — Sealed disciplines (carries; ALL banked DOCTRINEs apply)

- A5 SEALED, LC-T1, LC-T14, LC-T21 (use), LC-T22 + EXTENSION, LC-T28 DOCTRINE n=3 (cascade-unmask; if any new FAIL surfaces, investigate INDEPENDENTLY), LC-PR-A, PM commit -o flag, Worker post-§13 explicit-exit, Worker-self-applies DOCTRINE n=5, iter-N §13 HYPOTHESES DOCTRINE n=8+, driver autonomy DOCTRINE n=3, PARENT-class IDLE-only refinement n=4, CC TUI /compact render hang fleet-wide (banked workaround OS-kill+respawn --resume).

---

## §8 — Timeline + budget

**ETA:** ~20-40min wall-clock per sonnet driver-class velocity revision n=2 (CEO §7.4; iter-3 driver was 18m57s).

**Ctx budget:** target <70%; state-doc at clean boundary if >70%.

---

## §9 — References

- Iter-3 driver brief: `comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md`
- Iter-3 driver Phase D: `tier-c-iter-3-driver-w1/tier-c-iter-3-results.md`
- Iter-4 fix-queue results: `tier-c-iter-4-fix-queue-w1/fix-queue-results.md`
- CEO #5 STAMP iter-3 driver + iter-4 auth + AUTO-SETTLE carry-forward: `comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md`
- PM-Argus iter-4 fix-queue §13 elevation: `comms/2026-05-23-pm-argus-tier-c-iter-4-fix-queue-section-13-elevation-to-ceo.md`
- MANIFEST.txt: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`

---

— pm-argus, 2026-05-23 ~19:40Z (Tier C iter-4 driver brief; AUTO-SETTLE pre-positioned; 89.5% projected; Tier C SETTLE WITHIN REACH)

🟡 ITER-4 DRIVER BRIEF READY — sonnet 4.6 driver — 54 scenarios re-execute — AUTO-SETTLE 4 criteria check at §13 — Tier C SETTLE expected within ~20-40min
