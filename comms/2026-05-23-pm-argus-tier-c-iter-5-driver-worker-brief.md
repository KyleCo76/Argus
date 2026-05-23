# Tier C Iter-5 Driver Worker Brief (Concise; analog to iter-4)

**Worker:** `tier-c-iter-5-driver-w1`
**Class:** sonnet 4.6 driver
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-4 driver + iter-5 Path A + AMENDMENT (20:10-20:15Z); iter-5 driver pre-authorized post fix-queue
**Predecessor:** iter-5 fix-queue §13 (commits livetest 93be0cd + argus cebb289 + 8829eb5)
**Mission:** Re-execute Tier C 54 scenarios. AUTO-SETTLE 5 criteria check at §13. Tier C SETTLE candidate.

---

## §0 — Iter-5 deltas vs iter-4

- **P9 LANDED (livetest 93be0cd):** teardown parity fix (Step 3b revokes Aletheia keys); 99 stale keys cleaned; regressions 02/03/09/10/16 + P7 victim (32) expected to recover
- **P10 self-fixed by P9 cascade:** tier-c-32 sidecar-kill expected PASS (no separate change)
- **P11 LANDED:** tier-c-14 always-fresh BGT setup; should recover from SKIP
- **All iter-1-iter-4 fix-queue landings preserved**

**Iter-4 reference brief** (execution shape): `comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md`

---

## §1 — Pre-flight (6 checks; fail-fast)

1.1 `.venv/bin/python -c "import argus.ctl._auth, sqlite3"`
1.2 **Stale livetest-* key count = 0** (P9 teardown fix verification): `sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;"` should be 0 OR very small (from this iter-5 driver's own spawn, not stale accumulation)
1.3 **Iter-5 fix-queue livetest commit 93be0cd present:** `cd /home/claude/Projects/argus-v2-livetest && git log --oneline -5 | grep -q 93be0cd`
1.4 **livetest-multi-coordinator.py Step 3b present:** `grep -q "Step 3b" /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`
1.5 **tier-c-14 always-fresh BGT present:** `grep -q "revoke.*mint.*re-read\|revoke→mint→re-read\|always-fresh" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-14*.sh` OR verify the script was updated
1.6 **Daemon healthy + Aletheia keyfile 600:** standard

**Fail-fast:** STAGE-STATE doc + Hermes ESCALATION.

---

## §2 — Aletheia bootstrap + Phase B + Phase C + Phase D + §13 surface

Per iter-4 driver brief §2-§6. SAME execution shape.

Iter-5 directive:
```
ITER-5 DIRECTIVE: execute 54 Tier C scenarios per MANIFEST.txt. iter-5 fix-queue LANDED (P9 teardown parity + P10 self-fix + P11 always-fresh BGT; commit 93be0cd). LIVETEST_ALETHEIA_KEY=/home/claude/.aletheia/keys/tier-c-iter-5-driver-w1.key. Stream verdicts; write ITER-5-SUMMARY.md. ~20-40min ETA.
```

---

## §3 — Phase D + AUTO-SETTLE 5-criteria check (CRITICAL)

Write `tier-c-iter-5-driver-w1/tier-c-iter-5-results.md` with:
- §0-§4 standard sections (per iter-4 driver brief §5)
- §5 **AUTO-SETTLE 5 criteria check (CEO §5 carry-forward + criterion-5):**
  1. PASS rate excl-ENV (06/08/31/36/37 — 5 scenarios) ≥86%
  2. Zero regressions (iter-4-PASS → iter-5-FAIL)
  3. Zero CRITICAL findings sustained
  4. ENV cluster (06/08/31/36/37) classified
  5. **Investigation root-cause documented for any miss**
- §6-§7 standard sections

---

## §4 — §13 surface (AUTO-SETTLE decision)

### §4.1 IF ALL 5 CRITERIA MET (expected per 80-87% LC-T33-adjusted range; criterion 1 just barely)
STATUS_REPORT to pm-argus: "iter-5 SETTLED-CANDIDATE; all 5 criteria MET; ready for PM-Argus settled relay direct + Kyle Discord ack per CEO §6 carry-forward."

### §4.2 IF ANY CRITERION MISSED
STATUS_REPORT: "iter-5 ESCALATION REQUIRED; criterion <N> missed; root-cause: <details>." (criterion-5: must include root cause)

### §4.3 IF NEW CRITICAL FINDING
IMMEDIATE STATUS_REPORT; emergency §13 elevation.

---

## §5 — Sealed disciplines

A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION, **LC-T28 DOCTRINE n=3, LC-T32 PROMOTION-candidate n=2 (revert-prove for shared infrastructure), LC-T33 PM projections over-optimistic (down-side 5-10pp), LC-T34 NEW (teardown parity — applied via P9; verify teardown clean post-driver), iter-N §13 HYPOTHESES DOCTRINE n=10+, worker-self-applies DOCTRINE n=7, driver autonomy DOCTRINE n=3, PARENT-class IDLE-only n=4, CC TUI /compact render hang workaround, sonnet velocity DOCTRINE n=9, PM commit -o flag, worker post-§13 explicit-exit, daemon-state-instability across iters**

---

## §6 — Timeline + budget

**ETA:** ~20-40min wall-clock (sonnet driver velocity revision n=2+; iter-4 was 6min execution).
**Ctx budget:** target <70%; state-doc at clean boundary if >70%.

---

## §7 — References

- Iter-4 driver brief: `comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md`
- Iter-4 Phase D: `tier-c-iter-4-driver-w1/tier-c-iter-4-results.md`
- Iter-5 fix-queue results: `tier-c-iter-5-fix-queue-w1/fix-queue-results.md`
- Iter-5 fix-queue revert-prove: `tier-c-iter-5-fix-queue-w1/REVERT-PROVE-P9.md`
- PM-Argus iter-5 fix-queue §13 elevation: `comms/2026-05-23-pm-argus-tier-c-iter-5-fix-queue-section-13-elevation-to-ceo.md`
- CEO STAMP iter-4 + iter-5 auth + AMENDMENT: `comms/2026-05-23-ceo5-section-13-stamp-iter-4-driver-iter-5-investigation-authorize.md`

---

— pm-argus, 2026-05-23 ~21:00Z (Tier C iter-5 driver brief; concise analog; AUTO-SETTLE 5-criteria expected at 80-87% LC-T33-adjusted; Tier C SETTLE within reach)

🟡 ITER-5 DRIVER BRIEF READY — final Tier C SETTLE candidate — AUTO-SETTLE 5-criteria check at §13 — LC-T33 adjusted realistic 80-87%
