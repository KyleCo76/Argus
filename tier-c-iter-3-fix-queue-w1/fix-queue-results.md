# Tier C Iter-3 Fix-Queue Results

**Worker:** tier-c-iter-3-fix-queue-w1 (sonnet 4.6 PR-A class)
**Parent:** pm-argus
**Date:** 2026-05-23
**Aletheia claim:** id=b5bf7942, entry_scope=pm-argus
**Start:** ~18:10Z
**Commit:** 97716e8 (livetest repo master)

---

## §0 — Identity + timestamps

- Aletheia bootstrap: LC-T14 content-claim ✓ (id: b5bf7942-4c99-4c29-a281-a2795dea9a27)
- Bootstrap-ack STATUS_REPORT to pm-argus: trace_id d64eaec5aaef4d42 ✓
- All 8 pre-flight checks: PASS (1.1–1.8; 1.7 livetest 169 untracked=OK; 1.8 argus 2 pre-existing M=pre-documented)

---

## §1 — Per-priority verdicts

### P1: LC-T22 EXTENSION — tier-c-08 relocation (COMPLETE ✓)

**Action:** Removed tier-c-08 from execution position 8 (between tier-c-07 and tier-c-09).
Added to DAEMON-LIFECYCLE CHAOS block with inline doc comment.

**New MANIFEST chaos-at-end block:** 06 → 08 (NEW) → 31 → 32 → 33 → 36 → 37

**Acceptance check:** `tail -15 MANIFEST.txt | grep -cE "tier-c-(06|08|31|32|33|36|37)"` = 7 ✓

**Expected delta:** +4 PASS from cascade resolution (09, 10, 16, 18) + additional P3 cascade resolution (+1 for 27) = net +5 from P1.

### P2: Daemon restart in cleanup() traps for 31, 37 (COMPLETE ✓)

**Action:** Expanded single-line cleanup() in both scripts to multi-line with daemon restart:
- Check PID file → if dead or missing → call `bash "$LIVETEST_DIR/bin/livetest-daemon-start.sh"`
- Mechanism: livetest-daemon-start.sh (idempotent, uses env vars already exported by env.sh)
- Both scripts: bash syntax OK ✓

**Verdict analysis (HYPOTHESIS per Iter-N §13 HYPOTHESES DOCTRINE):**
The brief projects "+2 PASS (31, 37 themselves PASS)". Investigation reveals RESPAWN_OK=1 requires daemon auto-respawn within 40s. The livetest daemon has no supervisor/watchdog — `orchestrator-daemon` is started as `... &` with no restart mechanism. Therefore:
- 31: cleanup pre-test restarts daemon (good — daemon alive for chaos kill), but daemon doesn't auto-respawn → RESPAWN_OK=0 → **likely still FAIL (ENV-LIMIT)**
- 37: same analysis → **likely still FAIL (ENV-LIMIT)**
- **Cascade benefit:** 31's cleanup restarts daemon for 37 to run with live daemon; 37's cleanup restarts for scenarios after chaos block

**Expected delta:** +0 direct PASS for 31/37; cascade prevention benefit only. If ENV-LIMIT classification holds, iter-3 projection is 33-35/42 not 36/42.

### P3: tier-c-27 investigation (CLASSIFIED — cascade-resolved-by-P1)

**Investigation:** Both mints in iter-2 failed (rc_a=1 rc_b=1 active_tokens=0). Root cause: daemon was dead (cascade from tier-c-08 at position 8) when tier-c-27 ran. `argus-ctl mint-break-glass` requires live daemon → both fail with rc=1.

**Conclusion:** tier-c-27 is a cascade FAIL from P1's cascade chain. No script fix needed. P1 (08 at end) ensures daemon alive when 27 runs → one mint succeeds, one rejected → **PASS in iter-3**.

**Banking:** Confirms P1 cascade fix scope: 09, 10, 16, 18, 27 = +5 PASS (not just +4).

### P4: tier-c-18 investigation (CLASSIFIED — cascade-resolved-by-P1)

**Investigation:** dup_rejected=0 in iter-2. Root cause: `timeout 90s python3 ... spawn --specs-json` hangs when daemon infrastructure is down (coordinafor polls `orchestrator-ctl --endpoint admin_endpoint agent-list` post-spawn). With daemon dead (cascade from 08), spawn either times out (SPAWN_RC_A=124) or completes with FAILED status but the dup detection doesn't trigger cleanly.

**Conclusion:** cascade from 08 daemon kill. P1 (08 at end) → daemon alive when 18 runs → first spawn completes (<90s) → second spawn tries same tmux window name → spawn script returns rc=1 → coordinator returns `{"status":"FAILED","error":"rc=1"}` → DUP_REJECTED=1 → VERDICT=PASS. **No script fix needed.**

**Note:** tier-c-18 is already counted in P1's +4 cascade recovery. Not additional delta.

---

## §2 — Commit reference

**SHA:** `97716e8`
**Message:** `fix(tier-c/iter-3): fix-queue P1-P4 — LC-T22 EXTENSION + chaos cleanup + race/dup investigation`
**Files changed:** 3
- `scenarios/tier-c/MANIFEST.txt` (modified: tier-c-08 removed from pos 8, added to chaos-at-end)
- `scenarios/tier-c/tier-c-31-chaos-daemon-sigkill-mid-claim-run.sh` (new tracked file: cleanup() restart added)
- `scenarios/tier-c/tier-c-37-chaos-daemon-restart-with-active-claims-run.sh` (new tracked file: cleanup() restart added)

---

## §3 — LC-T22 EXTENSION audit results

**Grep pattern:** `kill.*daemon|daemon.*kill|sigkill.*daemon|orchestrator-ctl.*down`
**Matches found:** 4 scenarios
- `tier-c-06-daemon-restart-multi-session-survival-run.sh` (already at end ✓)
- `tier-c-08-session-key-continuity-daemon-restart-run.sh` (**NOT at end → P1 fix applied**)
- `tier-c-31-chaos-daemon-sigkill-mid-claim-run.sh` (already at end ✓)
- `tier-c-37-chaos-daemon-restart-with-active-claims-run.sh` (already at end ✓)

**Semantic analysis of non-grep-matched chaos-at-end scenarios:**
- `tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh`: kills sidecar (not daemon) → at end for chaos grouping, NOT daemon-kill
- `tier-c-33-chaos-state-db-truncate-mid-write-run.sh`: truncates state.db (not daemon) → at end for chaos grouping
- `tier-c-36-chaos-filesystem-readonly-mid-write-run.sh`: read-only mount (not daemon) → at end, ENV-LIMIT

**Conclusion:** No additional daemon-kill scenarios beyond the expected 7. Audit confirms only tier-c-08 was missing from chaos-at-end block.

---

## §4 — Smoke-PASS forward verification

**Scenarios tested (syntax + logic verification):**
- `tier-c-31`: bash -n → OK ✓; cleanup() restart logic correct ✓
- `tier-c-37`: bash -n → OK ✓; cleanup() restart logic correct ✓
- `tier-c-27`: bash -n → OK ✓; no script changes (cascade resolved by P1)
- `tier-c-18`: bash -n → OK ✓; no script changes (cascade resolved by P1)

**Full execution smoke-PASS note:** Full execution of 08/31/37 requires livetest env with active daemon + configured sessions. Driver (iter-3-driver-w1) will run all 42 executable scenarios and confirm actual verdicts. The cleanup restart mechanism in 31/37 is correct per livetest-daemon-start.sh interface (uses exported env vars from env.sh).

**MANIFEST order verification:**
```
# chaos-at-end block (tail -15):
tier-c-06-daemon-restart-multi-session-survival-run.sh
tier-c-08-session-key-continuity-daemon-restart-run.sh  ← NEW
tier-c-31-chaos-daemon-sigkill-mid-claim-run.sh
tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh
tier-c-33-chaos-state-db-truncate-mid-write-run.sh
tier-c-36-chaos-filesystem-readonly-mid-write-run.sh
tier-c-37-chaos-daemon-restart-with-active-claims-run.sh
```

---

## §5 — Banking observation candidates

### LC-T26 CANDIDATE (n=1, tier-c investigation evidence):
Cascade analysis revealed P1 (reordering ONE scenario) resolves FIVE distinct FAIL scenarios (09, 10, 16, 18, 27). Pattern: daemon-kill cascade multiplier is 4-5x the direct cascade count visible in scenario names. Investigation discipline: when daemon-kill scenario is misplaced, audit ALL downstream scenarios that might connect to daemon.

### LC-T27 CANDIDATE (n=1, P4 livetest-multi-coordinator):
`livetest-multi-coordinator.py` spawn dup-detection is cross-call (relies on tmux window name conflict → spawn script rc=1 → FAILED status) rather than explicit name registry. This means dup rejection is environment-dependent (requires first spawn to have created tmux window). Recommendation: add explicit name registry to coordinator for robust dup-rejection across daemon restarts.

### ENV-LIMIT confirmation (31, 37):
cleanup() daemon restart correctly handles "no supervisor" livetest environment by restarting daemon after chaos scenarios. However, the RESPAWN_OK=1 condition in 31/37 test logic requires daemon to auto-respawn DURING the test (not just in cleanup). Confirming ENV-LIMIT classification: 31/37 FAIL unless livetest daemon has supervisor/watchdog.

---

## §6 — §13 ask to PM-Argus

**Requesting §13 elevation with the following summary:**

- P1 COMPLETE: tier-c-08 relocated to chaos-at-end (LC-T22 EXTENSION DOCTRINE; +5 PASS cascade recovery projected: 09/10/16/18/27)
- P2 COMPLETE: cleanup() daemon restart in 31/37 (prevents cascade; 31/37 themselves likely still ENV-LIMIT FAIL)
- P3 CLASSIFIED: cascade-resolved-by-P1 (no script fix)
- P4 CLASSIFIED: cascade-resolved-by-P1 (no script fix)
- Commit: 97716e8

**Iter-3 PASS projection:** 33/42 = 78.6% conservative (P2 no direct gain); up to 35/42 = 83.3% if partial improvement. Both below 85.7% target.

**SETTLE candidate status:** UNCERTAIN. Target 36/42 requires 31 and 37 to both PASS, which requires daemon auto-respawn capability or supervisor. Recommending pm-argus review:
1. ENV-LIMIT reclassification: reclassify 31, 37, 06, 36 as FAIL-ENV (not counted in PASS rate denominator)
2. OR: add watchdog/supervisor to livetest daemon startup (enables 31/37 PASS)
3. OR: iter-4 if still below 79%

**Driver dispatch ready:** iter-3-driver-w1 can proceed with this commit.

---

— tier-c-iter-3-fix-queue-w1, 2026-05-23 ~18:30Z
🟡 ITER-3 FIX-QUEUE COMPLETE — P1/P2 DONE; P3/P4 classified cascade-resolved-by-P1 — commit 97716e8 — driver dispatch ready — SETTLE uncertain (ENV-LIMIT 31/37)
