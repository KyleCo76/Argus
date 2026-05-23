# Tier C Iter-4 Fix-Queue Worker Brief — PR-A Class

**Worker name:** `tier-c-iter-4-fix-queue-w1`
**Class:** sonnet 4.6 PR-A worker (PM-Argus-authored brief; PR-A direct-commit authority)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-3 driver + iter-4 P5-P8 authorize + AUTO-SETTLE CARRY-FORWARD (`comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md` §4-§6; 19:15Z)
**Predecessor:** iter-3 driver §13 escalation (commit 0b64450); iter-3 driver Phase D (31P/11F/11S/1F-LOW)
**Mission:** Land iter-4 4-priority fix-queue + smoke-PASS. Project ≥34/38 excl-ENV (≥89.5%) iter-4 PASS rate post-driver. Tier C SETTLE candidate at iter-4 driver §13 (auto-settle pre-positioned).

---

## §0 — Identity + Aletheia bootstrap (LC-T14 doctrine)

1. **Aletheia bootstrap (FIRST):** Read keyfile content at `~/.aletheia/keys/tier-c-iter-4-fix-queue-w1.key`. Pass content as `mcp__aletheia__claim(key=<content>)`. NEVER pass path; A5 SEALED.
2. **Bootstrap-ack STATUS_REPORT** to pm-argus within 5-10min.
3. **Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-c-iter-4-fix-queue-w1/`. Fix targets in `/home/claude/Projects/argus-v2-livetest/` AND possibly `/home/claude/Projects/kyle-projects/argus/` (P5 = real auth bug; may need argus source change).

---

## §1 — Pre-flight (8 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl._auth, sqlite3"` (P1 iter-1 LC-T21 module still imports)
1.2 `which argus-ctl tmux git`
1.3 **Iter-3 baseline readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md ]`
1.4 **Iter-3 commit 97716e8 present:** `cd /home/claude/Projects/argus-v2-livetest && git log --oneline -10 | grep -q 97716e8`
1.5 **P5 target script readable:** `[ -f /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh ]`
1.6 **P6 target script readable:** `[ -f /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-27-concurrency-break-glass-mint-race-run.sh ]`
1.7 **P7 target script readable:** `[ -f /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh ]`
1.8 **MANIFEST + ENV cluster classification source:** `grep -A 2 "DAEMON-LIFECYCLE CHAOS" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt | head -10` (current 7 daemon-lifecycle scenarios)

**Fail-fast:** write `tier-c-iter-4-fix-queue-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + STOP + Hermes ESCALATION.

---

## §2 — P5: Fix tier-c-18 dup_rejected logic (auth-layer real bug)

### §2.1 Scope (REAL BUG — investigation required per LC-T28 DOCTRINE candidate)

**Symptom (iter-3):** `dup_rejected=0` when duplicate Aletheia key bootstrap should be rejected. Per iter-3 driver §6: "real auth-layer bug (duplicate Aletheia key bootstrap not properly rejected). Was hidden by cascade in iter-1/iter-2."

**Per LC-T28 DOCTRINE candidate (cascade removal unmasks bugs):** investigate root cause INDEPENDENTLY. Do NOT assume scenario-script-fix-only. May need argus source change.

### §2.2 Investigation steps
1. Read `tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh` — what does dup_rejected logic test?
2. Identify the assertion logic — what value indicates PASS (dup_rejected=1)?
3. Trace the dup-rejection path:
   - argus claim-session called with already-claimed agent_id?
   - aletheia.db bootstrap conflict?
   - Cross-scope collision (per scenario name)?
4. Run scenario manually + observe RC + state at each step
5. If argus source change needed: locate the responsible module + identify the gap

### §2.3 Fix candidates
- **Test-script fix only:** if dup_rejected logic is in script (assertion bug)
- **Argus source fix:** if dup-rejection gate is missing in argus claim-session or aletheia.db bootstrap (likely; per iter-3 driver finding "REAL auth bug")
- Per CEO §4: P5 is a REAL bug (not env-limit); fix appropriately

### §2.4 Acceptance
- tier-c-18 PASS with dup_rejected=1 (duplicate properly rejected)
- Revert-prove if argus source change (per `feedback_proxy_assertion_reviewer_side_code_trace_load_bearing` — security/auth-class fix triggers revert-prove discipline)

### §2.5 Expected delta
+1 PASS

---

## §3 — P6: Fix tier-c-27 break-glass-mint-race (concurrency real bug)

### §3.1 Scope (REAL BUG — investigation required)

**Symptom (iter-3):** `rc_a=1 rc_b=1 active_tokens=0` — both concurrent mints fail; neither succeeds. Expected: at least ONE of N concurrent mints should succeed.

**Per LC-T28 DOCTRINE candidate:** investigate root cause INDEPENDENTLY. iter-1 had different failure mode (both succeeded); iter-2/iter-3 both fail. Pattern is sensitive to daemon state OR concurrency lock semantics.

### §3.2 Investigation steps
1. Read `tier-c-27-concurrency-break-glass-mint-race-run.sh` — what concurrent mint operations are tested?
2. Run scenario manually + observe RC + state of both mints
3. Investigate `argus-ctl mint-break-glass` concurrency semantics:
   - Is there a lock? (`break_glass_tokens` table; partial-unique index?)
   - Does first mint succeed + second properly rejected? OR both fail due to SQLite contention?
4. Cross-ref `feedback_sqlite_null_distinct_in_partial_unique.md` — if partial-unique on `WHERE rotated_out_at IS NULL`, NULL distinct may cause both inserts to succeed; need additional guard
5. Bank as LC-T29 candidate evidence if surfaces new pattern

### §3.3 Fix candidates
- **Concurrency fix:** ensure ≥1 of N succeeds (proper race resolution)
- **Schema fix:** application-level guard for partial-unique with NULL (per banked doctrine)
- **Mint sequencing:** if mint operations not atomic, wrap in transaction
- Per CEO §4: P6 is a REAL bug; fix appropriately

### §3.4 Acceptance
- tier-c-27 PASS with at-least-1-mint-succeeded semantics + dup properly rejected

### §3.5 Expected delta
+1 PASS

---

## §4 — P7: Fix tier-c-32 sidecar-sigkill cleanup

### §4.1 Scope (NEW finding from iter-3; previously SKIP)

**Symptom (iter-3):** `kill_rc=1 orphan_post=1` — sidecar kill returned RC=1 (failure); orphan_post=1 indicates cleanup didn't fully complete (orphan sidecar process remains).

**Newly executable in iter-3:** was SKIP in iter-2 ("no active agents"); P1 chaos-at-end relocation moved scenario position; now executes.

### §4.2 Investigation steps
1. Read `tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh` — what sidecar kill operation?
2. Run scenario manually + observe kill_rc + orphan_post + actual processes
3. Check sidecar lifecycle: how is sidecar normally terminated? What's the cleanup expectation?
4. Possibilities:
   - Sidecar PID stale/missing → kill RC=1
   - Sidecar restarted by daemon → cleanup signal lost
   - Cleanup trap incomplete (orphan cleanup gap)

### §4.3 Fix candidates
- Update test-script to handle sidecar-restart-during-kill (retry with fresh PID)
- Add explicit orphan cleanup to cleanup() trap
- OR: classify as ENV-LIMIT (if sidecar lifecycle is daemon-supervised and harness can't kill cleanly)

### §4.4 Acceptance
- tier-c-32 PASS with kill_rc=0 + orphan_post=0

### §4.5 Expected delta
+1 PASS

---

## §5 — P8: Add tier-c-08 to Kyle-ack ENV-LIMIT cluster (classification expansion)

### §5.1 Scope (CLASSIFICATION-only fix; no code change)

Add `tier-c-08-session-key-continuity-daemon-restart-run.sh` to the documented ENV-LIMIT Kyle-ack harness-gap cluster. Currently cluster = 06/31/36/37; expand to 06/08/31/36/37.

### §5.2 Implementation
- Update `MANIFEST.txt` chaos-at-end docstring header to document the 5-scenario ENV-LIMIT cluster
- Add inline comment to tier-c-08 script noting ENV-LIMIT classification (per LC-T22 EXTENSION daemon-lifecycle pattern; respawn_ok=0 matches 06/31/37)
- Update results aggregation logic (if any) to count 08 in ENV cluster

### §5.3 Rationale
Per iter-3 driver §7.2: kill_rc=1 respawn_ok=0 (identical pattern to 06/31/37); daemon-kill-during-test scenario; livetest env lacks systemd supervisor; would PASS in production systemd env.

### §5.4 Acceptance
- MANIFEST.txt + tier-c-08 script document ENV-LIMIT classification clearly
- Iter-4 driver's auto-settle criterion 4 (ENV-LIMIT cluster classified) covers 06/08/31/36/37

### §5.5 Expected delta
+0 direct PASS; classification fix lowers excl-ENV denominator by 1 (from 39 to 38)

---

## §6 — Commit + smoke-PASS

### §6.1 Commit discipline
- Use `git commit -o <paths>` flag (REQUIRED per banked discipline)
- Single bundled commit acceptable for fix-queue cluster
- If P5 requires argus source change (likely): separate commit for argus repo + commit for livetest repo
- Commit message template:
  ```
  fix(tier-c/iter-4): fix-queue P5-P8 — dup-reject + mint-race + sidecar + ENV-cluster-expansion
  
  P5: tier-c-18 dup_rejected fix — <Argus|test-script> layer (root-cause
  investigation per LC-T28 DOCTRINE).
  
  P6: tier-c-27 mint-race fix — concurrency lock / schema guard.
  
  P7: tier-c-32 sidecar-sigkill cleanup fix — <root cause>.
  
  P8: tier-c-08 → ENV-LIMIT cluster (06/08/31/36/37); MANIFEST docstring.
  
  Projected iter-4: 34/38 excl-ENV = 89.5%; AUTO-SETTLE criteria expected
  to be met per CEO carry-forward.
  
  Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
  ```

### §6.2 Smoke-PASS forward verification
Re-run affected scenarios POST-fix:
- tier-c-18 (P5 fix; expect dup_rejected=1 → PASS)
- tier-c-27 (P6 fix; expect ≥1 mint success → PASS)
- tier-c-32 (P7 fix; expect kill_rc=0 orphan_post=0 → PASS)

### §6.3 Revert-prove (P5 IF security-critical)
If P5 fix is in argus source AND security-relevant (auth gate): apply revert-prove discipline per LC-T21 precedent (stub fix; re-run scenario; verify FAIL re-appears; restore; verify PASS).

If P5 fix is test-script-only (assertion fix): forward smoke-PASS sufficient.

---

## §7 — §13 surface

After commits + smoke-PASS:

**Write `tier-c-iter-4-fix-queue-w1/fix-queue-results.md`** with:
- §0 identity + timestamps
- §1 per-priority verdict (P5/P6/P7/P8)
- §2 commit references (SHA[s])
- §3 P5 root-cause discovery (argus source layer? test-script layer? per LC-T28 investigation)
- §4 LC-T28 application evidence (did cascade-mask pattern recur? promote DOCTRINE if n=3+)
- §5 smoke-PASS forward verification results
- §6 banking observation candidates
- §7 §13 ask to PM-Argus

**§13 STATUS_REPORT to pm-argus** (Hermes; L0 fallback):
`iter-4 fix-queue COMPLETE. P5/P6/P7/P8 verdicts: <details>. Commit(s): <SHA(s)>. Iter-4 driver dispatch ready.`

---

## §8 — Sealed disciplines (carries; ALL banked DOCTRINEs apply per worker-self-applies)

- **A5 SEALED:** NEVER capture/log/print key bytes/hash/hex anywhere
- **LC-T1:** ABSOLUTE paths throughout
- **LC-T14:** Aletheia content-claim
- **LC-T21:** carrier (auth gate already landed; P5 may extend it or use it)
- **LC-T22 + EXTENSION:** semantic daemon-lifecycle classification (P8 applies)
- **LC-T28 CANDIDATE (BANKED n=2):** cascade removal unmasks bugs — investigate INDEPENDENTLY (do NOT assume cascade-only)
- **iter-N §13 HYPOTHESES DOCTRINE n=7+:** investigation authority — if discovered root cause differs from brief diagnosis, INVESTIGATE + document
- **Worker-self-applies DOCTRINE n=4:** cite + apply relevant banked memories from memory dir
- **PM commit -o flag ALWAYS** per `feedback_pm_commit_always_use_dash_o_flag`
- **Worker post-§13 explicit-exit (DOCTRINE n=8+):** send `exit` send-keys to own pane after §13 STATUS_REPORT
- **`feedback_sqlite_null_distinct_in_partial_unique`:** relevant for P6 if break-glass partial-unique on NULL

---

## §9 — Timeline + budget

**Estimated scope:** ~30-100 LoC across test-script(s) + possibly argus source for P5

**Estimated time (per sonnet velocity DOCTRINE n=6+):** ~15-45min wall-clock (P5 may extend if argus source investigation required)

**Phase breakdown:**
- Pre-flight + Aletheia bootstrap: 5min
- P5 investigation + fix: 15-25min (deepest scope)
- P6 investigation + fix: 10-20min
- P7 investigation + fix: 5-15min
- P8 classification update: 5min
- Smoke-PASS verification: 10-15min
- Revert-prove (if P5 security-critical): 10min
- Commit + §13 surface: 5min

**Stall threshold:** 45min without commit progress = self-state-doc + Hermes ESCALATION.

---

## §10 — Iter-4 driver dispatch handoff

Post §13 closure, PM-Argus authors iter-4 driver brief (analog to iter-3 driver brief) and dispatches. Iter-4 driver inherits all iter-1/iter-2/iter-3 P-fix landings + iter-4 P5-P8 landings. **AUTO-SETTLE PRE-AUTHORIZED CARRIES FORWARD** per CEO §6:
- PASS rate excl-ENV ≥86%
- Zero regressions
- Zero CRITICAL findings sustained
- ENV-LIMIT cluster (06/08/31/36/37 — NOW 5 scenarios after P8) properly classified

If MET: PM-Argus surfaces settled relay direct + Kyle Discord ack. No CEO §13 cycle needed.

---

— pm-argus, 2026-05-23 ~19:20Z (Tier C iter-4 fix-queue PR-A worker brief; sonnet 4.6; ~15-45min ETA; projected 34/38 = 89.5% AUTO-SETTLE; Tier C SETTLE within reach)

🟡 ITER-4 FIX-QUEUE BRIEF READY — sonnet 4.6 PR-A class — P5 dup-rejected (REAL bug) + P6 mint-race (REAL bug) + P7 sidecar (NEW) + P8 ENV-cluster — projected 89.5% AUTO-SETTLE → Tier C SETTLE candidate
