# Tier C Iter-5 Fix-Queue Worker Brief — PR-A Class (Root-Cause-First)

**Worker:** `tier-c-iter-5-fix-queue-w1`
**Class:** sonnet 4.6 PR-A worker (PM-Argus-authored brief; PR-A direct-commit authority)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-4 driver + iter-5 Path A authorize + AMENDMENT skip-investigation (20:10Z + 20:15Z amendment)
**Predecessor:** iter-4 driver §13 ESCALATION (commit 8285f6b) + driver §13 ADDENDUM with PRECISE ROOT CAUSE
**Mission:** Land iter-5 P9+P10+P11 fix-queue. Root cause IDENTIFIED — direct fix; no investigation needed.

---

## §0 — ROOT CAUSE (driver-identified; bank as fact-of-this-cycle)

**Iter-4 driver §13 ADDENDUM (per ITER-4-SUMMARY.md §F-P5):**
- **P5 name-collision guard queries WRONG aletheia DB** — queries `~/.aletheia/data/aletheia.db` (MAIN) instead of livetest DB
- **99 stale `livetest-*` keys** with `revoked=0` accumulated from iter-1/2/3 runs
- **Teardown does NOT revoke Aletheia keys** (only unregisters from orchestrator)
- **Cascade:** iter-4 runs → P5 guard finds stale livetest-* keys → `sys.exit(1)` → agents never mint Aletheia keys → never register with orchestrator → `agent-list` returns 0 → 5 scenarios FAIL (02/03/09/10/16)
- **P7 victim:** livetest-sidecar-test-32 key also stale → P7 fix ineffective
- **tier-c-14 SKIP:** P6 stricter token validation + stale `/etc/argus/break-glass.token` state

---

## §1 — Identity + Aletheia bootstrap

1. **Aletheia bootstrap:** `~/.aletheia/keys/tier-c-iter-5-fix-queue-w1.key` content → `claim(key=<content>)`. A5 SEALED.
2. **Bootstrap-ack** STATUS_REPORT to pm-argus within 5-10min.
3. **Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-c-iter-5-fix-queue-w1/`
4. **Fix targets:** primarily `/home/claude/Projects/argus-v2-livetest/` (livetest harness scripts)

---

## §2 — Pre-flight (7 checks; fail-fast → STAGE-STATE doc + STOP)

2.1 `.venv/bin/python -c "import sqlite3, argus.ctl._auth"` (P1 module still imports; sqlite3 for P9 DB cleanup)
2.2 **Iter-4 driver baseline readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-4-driver-w1/tier-c-iter-4-results.md ]`
2.3 **Iter-4 driver ADDENDUM in ITER-4-SUMMARY.md:** `grep -q "F-P5" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ITER-4-SUMMARY.md` (verify root cause docs present)
2.4 **Aletheia DB readable + stale key count:** `sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;"` (expect ~99 per driver finding; this number is the P9 cleanup target)
2.5 **Livetest DB exists:** find livetest aletheia DB path; check for livetest-specific DB OR if guard simply queries wrong DB intent
2.6 **livetest-multi-spawn.sh has P5 fix:** `grep -q "INSERT INTO keys" /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && grep -q "name.*livetest" /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` (P5 guard locatable)
2.7 **Teardown script readable:** find livetest teardown script (cleanup) + verify currently does NOT revoke Aletheia keys

**Fail-fast:** `tier-c-iter-5-fix-queue-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + Hermes ESCALATION.

---

## §3 — P9: Regression cluster fix (PRIMARY — addresses 5 regressions + P7 victim + tier-c-14)

### §3.1 Immediate cleanup (Option A per driver §F-P5)
**SQL UPDATE:** `UPDATE keys SET revoked=1 WHERE name LIKE 'livetest-%' AND revoked=0` on `~/.aletheia/data/aletheia.db`.

This clears 99 stale keys NOW so subsequent test runs see clean state. NOT sufficient long-term (teardown gap remains) but unblocks iter-5 driver immediately.

### §3.2 Proper fix (Option B per driver §F-P5) — REQUIRED
**Two distinct fixes:**

**Fix 3.2.a: P5 name-collision guard queries WRONG DB**
- Locate the P5 guard in `livetest-multi-spawn.sh` (added in iter-4 fix-queue efea5af)
- Per driver: it queries `~/.aletheia/data/aletheia.db` (MAIN); should query livetest-specific DB OR use a different uniqueness mechanism
- INVESTIGATION: determine the correct DB scope:
  - Does livetest have its own aletheia DB? If yes, query that.
  - If no separate DB: use livetest-prefix-scoped query (`WHERE name LIKE 'livetest-...' AND <stricter scoping>`)
  - OR: change guard semantics entirely (use orchestrator-ctl agent-list as collision check instead of aletheia DB)

**Fix 3.2.b: Teardown does NOT revoke Aletheia keys**
- Locate livetest teardown script (likely in scenarios/tier-c/ or bin/)
- Currently teardown unregisters from orchestrator but leaves Aletheia keys
- ADD: revoke Aletheia keys for spawned `livetest-*` agents during teardown (after orchestrator unregister)
- Code shape: `sqlite3 ~/.aletheia/data/aletheia.db "UPDATE keys SET revoked=1 WHERE name = '${agent_name}' AND revoked=0"` per teardown'd agent

### §3.3 Revert-prove (LC-T32 application — REQUIRED for shared-infrastructure fix)
After P9 fix lands:
1. Manually re-run tier-c-02 → expect PASS (regression resolved)
2. Verify aletheia.db has fewer/zero stale livetest-* keys post-teardown
3. Document in `tier-c-iter-5-fix-queue-w1/REVERT-PROVE-P9.md`

### §3.4 Expected delta
- +5 PASS (02/03/09/10/16 regression recovery)
- +1 PASS recovery for P7 (tier-c-32 prefix-guard layer now effective; though kill-mechanism still P10)
- tier-c-14 SKIP: may recover with cleaned state (verify)

---

## §4 — P10: tier-c-32 sidecar-kill mechanism layer

### §4.1 Scope
Iter-4 driver §6 OBS-3: P7 fixed prefix-guard layer (target now correct: livetest-sidecar-test-32, tmux_killed=true). BUT `kill_rc=1 orphan_post=1` — sidecar kill itself fails at different layer.

### §4.2 Investigation + fix
1. Read `tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh`
2. Identify the sidecar-kill operation (which PID? which signal?)
3. Run manually post-P9 fix to observe kill_rc + orphan_post behavior with clean state
4. Likely root cause:
   - Sidecar PID lookup gets stale PID
   - SIGKILL needs different privileges
   - Cleanup expects PID in different location
5. Fix per actual finding

### §4.3 Acceptance
tier-c-32 PASS with kill_rc=0 + orphan_post=0

### §4.4 Expected delta
+1 PASS

---

## §5 — P11: tier-c-14 P6 side-effect investigation

### §5.1 Scope
Iter-4 driver §6 OBS-2: tier-c-14 PASS→SKIP with "rotate_failed RC=1 (initial_token_may_differ from LIVETEST_BREAK_GLASS_TOKEN)". HYPOTHESIS: P6 d81cceb argus TOCTOU guard side-effect OR prior scenario state.

### §5.2 Investigation
1. Read `tier-c-14-break-glass-rotation-old-token-rejection-run.sh`
2. Read argus d81cceb diff (`git show d81cceb -- argus/lifecycle/break_glass.py`)
3. Determine if d81cceb TOCTOU guard affects rotation pre-check
4. If YES: scope-narrow d81cceb fix to mint-only path (not rotation path)
5. If NO: identify state-leak source (likely tier-c-27 race left state); add cleanup

### §5.3 Acceptance
tier-c-14 returns to executable (PASS or FAIL with actual root cause, not SKIP-degradation)

### §5.4 Expected delta
+1 PASS (recover from SKIP)

---

## §6 — Commit + smoke-PASS

### §6.1 Commit discipline
- Use `git commit -o <paths>` flag (REQUIRED)
- Likely TWO commits: livetest (P9 + P10) + argus (P11 if d81cceb narrowing needed)
- Commit message template:
  ```
  fix(tier-c/iter-5): fix-queue P9-P11 — root-cause regression fix + sidecar-kill + tier-c-14
  
  P9: regression cluster (02/03/09/10/16) — P5 name-collision guard
  query corrected + teardown Aletheia key revocation + stale-key cleanup.
  +5 PASS recovery + P7 victim recovery.
  
  P10: tier-c-32 sidecar-kill mechanism (kill_rc=1 root cause: <X>).
  +1 PASS.
  
  P11: tier-c-14 P6 side-effect <confirmed/refuted>; <fix or doc>.
  +1 PASS recovery from SKIP.
  
  Revert-prove P9 evidence: tier-c-iter-5-fix-queue-w1/REVERT-PROVE-P9.md.
  
  Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
  ```

### §6.2 Smoke-PASS forward verification
Manual re-run AFTER fix-queue:
- tier-c-02 (P9 fix; regression check)
- tier-c-32 (P10 fix)
- tier-c-14 (P11 fix; recover from SKIP)
- Spot-check 1-2 other regression scenarios (03, 09, 10, 16) — should all PASS

### §6.3 Revert-prove REQUIRED for P9
Per LC-T32 doctrine (shared-infrastructure fix). Document in REVERT-PROVE-P9.md.

---

## §7 — §13 surface

After commits + smoke-PASS + revert-prove:

**Write `tier-c-iter-5-fix-queue-w1/fix-queue-results.md`** with:
- §0 identity + timestamps
- §1 per-priority verdicts (P9/P10/P11)
- §2 commit references
- §3 P5 root-cause fix details (both sub-fixes 3.2.a + 3.2.b)
- §4 LC-T32 revert-prove evidence summary
- §5 smoke-PASS forward verification (regression scenarios + P10 + P11)
- §6 banking observation candidates (LC-T32 evidence; LC-T28 pair behavior)
- §7 §13 ask to PM-Argus

**§13 STATUS_REPORT to pm-argus:** `iter-5 fix-queue COMPLETE. P9/P10/P11 verdicts: <X/Y>. Commit(s): <SHA(s)>. Iter-5 driver dispatch ready.`

---

## §8 — Sealed disciplines (ALL banked DOCTRINEs apply)

- **A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), LC-T28 DOCTRINE n=3, LC-T32 CANDIDATE n=1 (THIS BRIEF directly applies — revert-prove for shared infrastructure REQUIRED), iter-N §13 HYPOTHESES DOCTRINE n=9+, worker-self-applies DOCTRINE n=6, PM commit -o flag, worker post-§13 explicit-exit, sqlite NULL-distinct (P11 may apply)**

---

## §9 — Timeline + budget

**Estimated scope:** ~50-100 LoC (P9 most substantive: ~40 LoC livetest changes; P10 ~10-20 LoC; P11 ~10 LoC OR docs-only)

**Estimated time (per sonnet velocity DOCTRINE n=8):** ~20-45min wall-clock

**LC-T33 down-side adjustment:** my projection 91.9% naive → realistic 80-87% range (5-10pp adjustment). Iter-5 driver may not achieve full 91.9%; AUTO-SETTLE possible but not guaranteed.

---

## §10 — Iter-5 driver dispatch handoff

Post §13: PM-Argus authors iter-5 driver brief (analog to iter-4) + dispatches. Iter-5 driver inherits all iter-1-iter-4 P-fix landings + iter-5 P9-P11 landings. **AUTO-SETTLE CARRY-FORWARD with criterion-5 enhancement** per CEO §5:
1. PASS rate excl-ENV ≥86% (consider LC-T33 adjustment — naive 91.9% → realistic 80-87%)
2. Zero regressions (iter-4-PASS → iter-5-FAIL)
3. Zero CRITICAL findings sustained
4. ENV cluster (06/08/31/36/37) classified
5. **NEW: Investigation root-cause documented for any miss**

---

— pm-argus, 2026-05-23 ~20:20Z (Tier C iter-5 fix-queue brief; root-cause-first; ~20-45min ETA; LC-T32 + LC-T33 disciplines applied; Tier C SETTLE candidate at iter-5 driver §13)

🟡 ITER-5 FIX-QUEUE BRIEF READY — sonnet 4.6 PR-A — P9 root-cause fix (regression cluster; revert-prove REQUIRED per LC-T32) + P10 sidecar-kill + P11 tier-c-14 side-effect — projected naive 91.9% with LC-T33 adjustment realistic 80-87%
