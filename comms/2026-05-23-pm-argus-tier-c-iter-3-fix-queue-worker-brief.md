# Tier C Iter-3 Fix-Queue Worker Brief — PR-A Class

**Worker name:** `tier-c-iter-3-fix-queue-w1`
**Class:** sonnet 4.6 PR-A worker (PM-Argus-authored brief; PR-A direct-commit authority)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-2 + iter-3 Path A authorize (`comms/2026-05-23-ceo5-section-13-stamp-iter-2-iter-3-authorize.md` §4-§5; 18:00Z)
**Predecessor:** iter-2 driver §13 (`tier-c-iter-2-driver-w1/tier-c-iter-2-results.md`); iter-2 §13 elevation (c634de1)
**Mission:** Land iter-3 4-priority fix-queue + smoke-PASS. Project ≥36/42 (≥85.7%) iter-3 PASS rate post-driver. Tier C SETTLE candidate at iter-3 §13.

---

## §0 — Identity + Aletheia bootstrap (LC-T14 doctrine)

1. **Aletheia bootstrap (FIRST):** Read keyfile content at `~/.aletheia/keys/tier-c-iter-3-fix-queue-w1.key`. Pass file CONTENT as `mcp__aletheia__claim(key=<content>)`. NEVER pass path; NEVER quote key bytes (A5 SEALED).
2. **Bootstrap-ack STATUS_REPORT** to pm-argus within 5-10min (Hermes; L0 fallback per `feedback_hermes_send_message_handler_stall`).
3. **Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-c-iter-3-fix-queue-w1/` (cd here for relative work). Repo root: `/home/claude/Projects/kyle-projects/argus/` AND `/home/claude/Projects/argus-v2-livetest/` (P1-P4 ALL in livetest repo; no argus source changes).
4. **Identity scope:** entry_scope=pm-argus + agent_id=tier-c-iter-3-fix-queue-w1.

---

## §1 — Pre-flight (8 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl._auth"` (P1 LC-T21 module from iter-1 fix-queue still imports)
1.2 `which argus-ctl tmux git`
1.3 **Iter-2 baseline readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md ]`
1.4 **LC-T22 EXTENSION semantic audit:** `grep -lE "kill.*daemon|daemon.*kill|sigkill.*daemon|orchestrator-ctl.*down" /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*.sh | xargs -n1 basename` — enumerate ALL daemon-kill scenarios (expect 06, 08, 31, 32, 33, 37; possibly more)
1.5 **Daemon health:** `pgrep -f orchestrator-daemon > /dev/null`
1.6 **Aletheia keyfile present + perms:** `[ "$(stat -c '%a' ~/.aletheia/keys/tier-c-iter-3-fix-queue-w1.key)" = "600" ]`
1.7 **Git state clean (livetest):** `cd /home/claude/Projects/argus-v2-livetest && git status --short | wc -l` (expect 0 OR pre-document any expected unstaged)
1.8 **Git state clean (argus):** `cd /home/claude/Projects/kyle-projects/argus && git status --short | grep -v "^?" | wc -l` (no unstaged tracked changes)

**Fail-fast:** write `tier-c-iter-3-fix-queue-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + STOP + Hermes ESCALATION.

---

## §2 — P1: Move tier-c-08 to chaos-at-end (LC-T22 EXTENSION)

### §2.1 Scope
- File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`
- Action: relocate `tier-c-08-session-key-continuity-daemon-restart-run.sh` line from position 8 to chaos-at-end block (after tier-c-06)
- Preserve docstring; add tier-c-08 inline to LC-T22 chaos-at-end block

### §2.2 LC-T22 EXTENSION audit (per banked DOCTRINE)
Pre-flight check 1.4 enumerated all daemon-kill scenarios via semantic grep. If grep surfaces ANY additional scenarios beyond the known 7 (06, 08, 31, 32, 33, 36, 37), include them in the relocation. Document discovered scenarios in commit message.

**Discovery method (per LC-T22 EXTENSION DOCTRINE):**
- `grep -lE "kill.*daemon|daemon.*kill|sigkill.*daemon|orchestrator-ctl.*down" scenarios/tier-c/tier-c-*.sh`
- Semantic analysis: does scenario PURPOSE involve testing daemon-lifecycle?
- Cross-check: scenarios with `chaos-` prefix in name should already be at end; semantic-only matches are the new finds

### §2.3 Acceptance
- `tail -10 MANIFEST.txt | grep -cE "tier-c-(06|08|31|32|33|36|37)" >= 7` (all 7 daemon-kill scenarios at end; +08)
- Re-run iter-2 directive verifies: tier-c-09/10/16/18 NOT cascade-FAIL from 08

### §2.4 Expected delta
+4 PASS (recovery of 09, 10, 16, 18 cascade)

---

## §3 — P2: Daemon restart in chaos cleanup() traps (31, 37)

### §3.1 Scope
- Files:
  - `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-31-chaos-daemon-sigkill-mid-claim-run.sh`
  - `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-37-chaos-daemon-restart-with-active-claims-run.sh`
- Action: Add daemon-restart command to existing `cleanup()` trap in each script

### §3.2 Implementation
After the existing cleanup operations in each script, add daemon-restart:
```bash
# LC-T22 EXTENSION: restart daemon after chaos-kill so subsequent scenarios + iter cleanup work
cleanup() {
    # ... existing cleanup ops preserved ...
    # Daemon restart (post-chaos recovery; non-blocking; idempotent)
    if ! pgrep -f orchestrator-daemon > /dev/null; then
        sudo systemctl start orchestrator-daemon 2>/dev/null || /home/claude/.local/bin/orchestrator-daemon --daemon 2>/dev/null || true
        sleep 2  # allow daemon to settle
    fi
}
```

Use the SAME mechanism iter-1 driver used for cascade-recovery (auto-detect + restart). Document in script comment.

### §3.3 Acceptance
- tier-c-31 verdict: PASS post-restart (daemon back up after chaos kill)
- tier-c-37 verdict: PASS post-restart
- Subsequent scenarios in iter-3 do NOT cascade-FAIL from 31/37 daemon kill

### §3.4 Expected delta
+2 PASS (31, 37 themselves PASS; non-cascade)

---

## §4 — P3: Investigate + fix tier-c-27 (race mode change)

### §4.1 Scope
- File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-27-concurrency-break-glass-mint-race-run.sh`
- Symptom (iter-2): both mint attempts FAILED (rc_a=1 rc_b=1 active_tokens=0); iter-1 had both SUCCEEDED (rc_a=0 rc_b=0 active_tokens=2)
- Diagnosis: race behavior sensitive to daemon restart state

### §4.2 Investigation steps
1. Read script + identify what changed semantically vs iter-1
2. Cross-ref iter-1 PASS state vs iter-2 FAIL state
3. Likely root cause: post-daemon-restart state (db.locked OR daemon-startup-incomplete OR auth-token-bootstrap-missing)
4. Bank as LC-T25 candidate evidence (n=2 if confirmed)

### §4.3 Fix candidate(s)
- Pre-race state verification: wait for daemon ACTIVE state before launching mint commands
- OR: clear state.db.break_glass_tokens before test (idempotent test setup)
- OR: classify as ENV-DEPENDENT (post-chaos race) and Kyle-ack per Path B precedent

### §4.4 Acceptance
- tier-c-27 PASS with at-least-1-mint-succeeded semantics; OR
- tier-c-27 classified as FAIL-ENV-DEPENDENT with documented root cause in script header comment

### §4.5 Expected delta
+1 PASS if fixable; +0 if classified as ENV-DEPENDENT

---

## §5 — P4: Fix tier-c-18 dup_rejected logic

### §5.1 Scope
- File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh`
- Symptom (iter-2): `dup_rejected=0` (expected dup rejection logic to mark dup_rejected=1)
- Diagnosis: test-script logic may be inverted OR may depend on cascading daemon state

### §5.2 Investigation steps
1. Read script — what does dup_rejected logic test?
2. Identify assertion logic — what value indicates PASS vs FAIL?
3. Check whether iter-2 daemon-down cascade contaminated this scenario

### §5.3 Fix candidate(s)
- Likely: P2 fix (daemon restart) + P1 fix (tier-c-08 reorder) resolves cascading state issue
- If still FAIL post-P1+P2: deeper investigation needed; may not be fixable in iter-3

### §5.4 Acceptance
- tier-c-18 PASS with dup_rejected logic correctly indicating duplicate detection
- OR: classified as cascade-FAIL-now-fixed-by-P1+P2 (verify in driver iter-3)

### §5.5 Expected delta
+1 PASS if fixable in fix-queue OR via P1+P2 cascade recovery; +0 if persistent

---

## §6 — Commit + smoke-PASS

### §6.1 Commit discipline (per `feedback_pm_commit_always_use_dash_o_flag`)
- Use `git commit -o <paths>` flag (REQUIRED)
- Single bundled commit acceptable for fix-queue cluster
- Commit message template:
  ```
  fix(tier-c/iter-3): fix-queue P1-P4 — LC-T22 EXTENSION + chaos cleanup + race + dup
  
  P1 LC-T22 EXTENSION: move tier-c-08 to chaos-at-end (semantic
  daemon-kill classification; n=2 evidence iter-1+iter-2 promotes
  DOCTRINE). +4 PASS recovery (09/10/16/18 cascade resolved).
  
  P2: daemon restart in 31/37 cleanup() traps; +2 PASS.
  
  P3 tier-c-27: <fix-or-classify-as-ENV>; +<0-or-1> PASS.
  
  P4 tier-c-18: <fix-or-defer>; +<0-or-1> PASS.
  
  Projected iter-3 PASS rate: 36/42 = 85.7% (above 79% settled).
  
  Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
  ```

### §6.2 Smoke-PASS forward verification
Manually re-run affected scenarios POST-fix-queue:
- tier-c-08 (verify it FAILs gracefully without cascade — if 09/10/16/18 then run sequentially post-08, they should PASS)
- tier-c-31 (verify PASS post-cleanup-trap-restart)
- tier-c-37 (verify PASS post-cleanup-trap-restart)
- tier-c-27 (if fixed; verify PASS)
- tier-c-18 (if fixed; verify PASS)

### §6.3 NO revert-prove required for iter-3 fix-queue
P1 LC-T21 security gate is the ONLY scope requiring revert-prove (banked discipline for security-critical). Iter-3 fixes are all ENV/SCRIPT-level, not security-critical. Forward smoke-PASS is sufficient.

---

## §7 — §13 surface

After commits + smoke-PASS:

**Write `tier-c-iter-3-fix-queue-w1/fix-queue-results.md`** with:
- §0 identity + timestamps
- §1 per-priority verdict (P1/P2/P3/P4)
- §2 commit reference (SHA)
- §3 LC-T22 EXTENSION audit results (additional daemon-kill scenarios found, if any)
- §4 smoke-PASS forward verification results
- §5 banking observation candidates
- §6 §13 ask to PM-Argus

**§13 STATUS_REPORT to pm-argus** (Hermes; L0 fallback):
`iter-3 fix-queue COMPLETE. P1/P2/P3/P4 verdicts: <X/Y>. Commit: <SHA>. Iter-3 driver dispatch ready.`

---

## §8 — Sealed disciplines (carries; do NOT re-derive)

- **A5 SEALED:** NEVER capture/log/print key bytes/hash/hex anywhere.
- **LC-T1:** ABSOLUTE paths throughout.
- **LC-T14:** Aletheia content-claim (read keyfile content + claim).
- **LC-T21:** auth gate (already landed; iter-3 fix-queue doesn't touch argus auth code).
- **LC-T22 + EXTENSION:** semantic daemon-kill classification; chaos-at-end for ALL such scenarios (this brief P1).
- **LC-T23 PATTERN-tier n=2:** test-script SQL schema drift pre-flight; if any script touches SQL, verify column names against `.schema`.
- **Iter-N §13 HYPOTHESES DOCTRINE n=2:** iter-2 §13 diagnoses are hypotheses; if fix-attempt reveals different root cause, INVESTIGATE + document; don't force-fit the original diagnosis.
- **Worker self-applies banked doctrines (PATTERN n=2):** cite + apply relevant doctrines from memory without prompting.
- **PM commit -o flag ALWAYS** per `feedback_pm_commit_always_use_dash_o_flag`.
- **Worker post-§13 explicit-exit (DOCTRINE n=8+):** send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

---

## §9 — Timeline + budget

**Estimated scope:** ~20-50 LoC total across MANIFEST.txt + 2-4 test scripts.

**Estimated time (per sonnet 4.6 substantive-fix velocity DOCTRINE n=5):** ~15-30min (0.10-0.15x of scope-feel ~2-3hr).

**Phase breakdown:**
- Pre-flight + Aletheia bootstrap: 5min
- P1 MANIFEST relocation + LC-T22 EXTENSION audit: 5-10min
- P2 cleanup() trap additions: 5min
- P3 investigation + fix-or-classify: 10-15min (depends on root cause depth)
- P4 investigation + fix-or-defer: 5-10min
- Smoke-PASS verification: 5-10min
- Commit + §13 surface: 5min

**Stall threshold:** 30min without commit progress = self-state-doc + Hermes ESCALATION.

---

## §10 — Iter-3 driver dispatch handoff

Post §13 closure, PM-Argus authors iter-3 driver brief (analog to iter-2 driver brief) and dispatches. Iter-3 driver inherits all iter-1+iter-2 P-fix landings + iter-3 P1-P4 landings. Target ≥36/42 (≥85.7%); zero CRITICAL sustained. Tier C SETTLE candidate at iter-3 §13.

---

— pm-argus, 2026-05-23 ~18:05Z (Tier C iter-3 fix-queue PR-A worker brief; sonnet 4.6; ~15-30min ETA; projected +8 PASS → 85.7%; Tier C SETTLE on iter-3 verdict)

🟡 ITER-3 FIX-QUEUE BRIEF READY — sonnet 4.6 PR-A class — P1 LC-T22 EXTENSION + P2 cleanup-traps + P3 tier-c-27 + P4 tier-c-18 — projected 85.7% → Tier C SETTLE candidate
