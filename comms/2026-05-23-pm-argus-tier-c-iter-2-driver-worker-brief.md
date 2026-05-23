# Tier C Iter-2 Driver Worker Brief

**Worker name:** `tier-c-iter-2-driver-w1`
**Class:** sonnet 4.6 driver (analog to iter-1 driver `tier-c-iter-1-driver-w1`)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-1 + Path A authorize (`comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md` §4) + CEO #5 fix-queue §13 STAMP standing
**Predecessor:** Tier C iter-1 fix-queue worker §13 (`tier-c-iter-1-fix-queue-w1/fix-queue-results.md`; commits argus 57cab0b + livetest 7c85191)
**Mission:** Re-execute Tier C 54 scenarios against fix-queue-LANDED state. Target ≥30P/38 executable (≥79%) + zero CRITICAL findings sustained. Settled-or-iter-3 decision at §13.

---

## §0 — Identity + iter-2 vs iter-1 delta

**Worker identity:** sonnet 4.6 driver class; PM-Argus child; entry_scope=pm-argus + agent_id=tier-c-iter-2-driver-w1

**Iter-2 DELTA vs iter-1 (no Phase A authoring; scenarios + manifest pre-existing):**
- **Phase A SUPPRESSED:** 54 scenario scripts ALREADY exist at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`. NO re-authoring. Verify-only.
- **MANIFEST.txt re-ordered (P2 LC-T22 landed):** daemon-lifecycle chaos (06, 31, 32, 33, 36, 37) at positions 49-54 (END). Execute in NEW order.
- **LIVETEST_ALETHEIA_KEY auth gate ACTIVE (P1 LC-T21 landed):** iter-2 MUST use a VALID Aletheia key for argus-ctl calls. Worker keyfile at `~/.aletheia/keys/tier-c-iter-2-driver-w1.key` (read-write; entry_scope=pm-argus) is the canonical key.
- **cross-pm-probe operational (P4 landed):** §2.9.1-2.9.4 (tier-c-41-44) now EXECUTABLE.
- **F-iter4-1 SQL schema fixes (P3 landed):** tier-c-14/28 use `rotated_out_at IS NULL` + `created_at`/`id` semantics.

**Iter-1 reference brief** (execution shape + Phase B-D template): `comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md` (read for execution shape; do NOT re-author Phase A scope).

---

## §1 — Pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl.claim_session, argus.ctl._auth"` (import gate; verifies P1 _auth module exists)
1.2 `which argus-ctl ruff pyright tmux`
1.3 **P1 auth gate verification:** `LIVETEST_ALETHEIA_KEY=/tmp/nonexistent.key argus-ctl claim-session test-iter2-fake --no-verify-tmux 2>&1 | grep -q "auth: keyfile missing" && echo OK || echo FAIL` (negative test: missing keyfile rejected by gate)
1.4 **MANIFEST.txt ordering verification:** `tail -10 /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt | grep -E "tier-c-(06|31|32|33|36|37)" | wc -l` (expect ≥6; chaos at END per LC-T22)
1.5 **54 scripts present:** `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh | wc -l` (expect 54)
1.6 **livetest env.sh xxd encoding (P3 dep):** `grep -q "xxd -p /etc/argus/break-glass.token" /home/claude/Projects/argus-v2-livetest/env.sh` (expect match)
1.7 **cross-pm-probe setup operational (P4 dep):** `python3 /home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py setup 2>&1 | tail -3 && echo "RC=$?"` (expect RC=0)
1.8 **Daemon health:** `pgrep -f orchestrator-daemon > /dev/null && pgrep -f hermes-sidecar | wc -l` (expect daemon running)
1.9 **Aletheia keyfile present:** `[ -f ~/.aletheia/keys/tier-c-iter-2-driver-w1.key ] && [ "$(stat -c '%a' ~/.aletheia/keys/tier-c-iter-2-driver-w1.key)" = "600" ]`
1.10 **Iter-1 baseline results readable:** `[ -f /home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md ]` (Phase D verdict matrix comparison)

**Fail-fast:** write `tier-c-iter-2-driver-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` + STOP + Hermes ESCALATION to pm-argus.

---

## §2 — Aletheia bootstrap (LC-T14 doctrine)

Read keyfile CONTENT at `~/.aletheia/keys/tier-c-iter-2-driver-w1.key` + pass content as `mcp__aletheia__claim(key=<content>)`. NEVER pass path. NEVER quote key bytes (A5 SEALED).

Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0 send-keys file-pointer fallback per `feedback_hermes_send_message_handler_stall`).

---

## §3 — Phase B: test-CEO disposition + iter-2 directive

### §3.1 test-CEO disposition
Per iter-1 driver brief §3 (read for full shape). Summary:
- Check `tmux has-session -t livetest-ceo` + capture-pane
- If exists + idle (at ❯) + ctx<70% → RE-USE
- Else fresh-spawn via `/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh`

### §3.2 Iter-2 directive (send to test-CEO via tmux send-keys)
```
ITER-2 DIRECTIVE: execute 54 Tier C scenarios per MANIFEST.txt (NEW order; chaos at END positions 49-54). LIVETEST_ALETHEIA_KEY required for argus-ctl calls — use /home/claude/.aletheia/keys/tier-c-iter-2-driver-w1.key as your auth key. Stream verdicts to scenarios/tier-c/results/. Write ITER-2-SUMMARY.md when complete with bucket counts + per-scenario verdict matrix. Commit to argus-v2-livetest repo. ~80-120min ETA.
```

(Customize per current test-CEO context window state; if low, suggest /clear first.)

### §3.3 Phase B state doc + STATUS_REPORT
Write `tier-c-iter-2-driver-w1/PHASE-B-CEO-DISPATCH.md` + Hermes STATUS_REPORT to pm-argus.

---

## §4 — Phase C: monitoring (per iter-1 driver brief §4)

Cadence: 15-20min check-ins. Stall threshold: 15min. Pane-probe gate before entering monitoring loop (verify test-CEO directive accepted + processing visible).

**Key monitoring observations (banked from iter-1):**
- livetest-ceo may EXIT unexpectedly mid-chaos-batch (iter-1 evidence at scenario 34) — if observed, AUTONOMOUSLY: (a) restart daemon if down; (b) run remaining scenarios DIRECTLY via bash; (c) STATUS_REPORT to pm-argus
- Daemon-lifecycle chaos at positions 49-54 will kill daemon — expect daemon DOWN after position 49+
- Driver MUST restart daemon for any post-chaos verification (or accept FAIL-ENV-DEPENDENT classification for any chaos-cascade scenarios)

**Autonomy directive (CEO §6.6 ratification + n=2+ doctrine evidence path):** iter-1 driver autonomy pattern (direct-execute fallback when test-CEO exits) IS the model shape. Display same discipline if test-CEO exits or stalls.

---

## §5 — Phase D: verdict matrix + iter-1 comparison

Write `tier-c-iter-2-driver-w1/tier-c-iter-2-results.md` with:
- §0 identity + timestamps
- §1 verdict summary (PASS/FAIL/SKIP/FINDING/total; PASS rate executable; PASS rate vs iter-1 delta)
- §2 per-scenario verdict matrix (54 rows; PASS/FAIL/SKIP/FINDING)
- §3 findings inventory (CRITICAL findings; should be zero per CEO §4 target)
- §4 iter-1 → iter-2 delta analysis:
  - Scenarios that FIXED (iter-1 FAIL → iter-2 PASS); attribute to which P-fix
  - Scenarios that REGRESSED (iter-1 PASS → iter-2 FAIL); investigate
  - Scenarios still FAILing; classification (env-dep/scenario-bug/persistent-known)
- §5 cross-cutting observations
- §6 banking observation candidates
- §7 Settled-or-iter-3 recommendation

---

## §6 — §13 surface (settled-or-iter-3 gate decision)

### §6.1 Settled criteria (per CEO §4)
- PASS rate ≥79% (≥30/38 executable)
- Zero CRITICAL findings sustained
- All P1-P4 fix verifications PASS (tier-c-51, tier-c-14, tier-c-41 confirmed)
- No new MEDIUM+ findings discovered

### §6.2 Iter-3 trigger criteria
- PASS rate <79% — analyze failures, propose iter-3 fix-queue
- Any new CRITICAL FINDING surfaces
- Regression detected (iter-1 PASS → iter-2 FAIL)

### §6.3 §13 STATUS_REPORT to pm-argus
Hermes message with: scenarios complete (X/54); verdict bucket counts; PASS rate; iter-1 delta; settled-or-iter-3 recommendation; CRITICAL findings (if any); commit SHA.

---

## §7 — Sealed disciplines (carries; do NOT re-derive)

- **A5 SEALED:** NEVER capture/log/print session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes. Shape-only metadata.
- **LC-T1:** ABSOLUTE paths throughout.
- **LC-T14:** Aletheia content-claim (read keyfile content + claim).
- **LC-T21:** auth gates DB-validate (already landed via P1; iter-2 USES the gate with valid key).
- **LC-T22:** chaos-at-end ordering (already landed via P2; verify execution honors NEW manifest order).
- **LC-T23 (PATTERN n=2; potentially DOCTRINE if surfaces n=3 in iter-2):** test script SQL schema drift pre-flight verification — if any new schema-driven scenarios surface, verify column names match `.schema` before authoring.
- **Worker post-§13 explicit-exit (DOCTRINE n=8+):** send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed (per `feedback_worker_post_section13_lingering_pattern`).
- **PARENT-class explicit-Enter IDLE-only (n=4 ratified):** for any nested test-CEO/test-PM/test-TL send-keys, fire Enter ONLY at IDLE ❯ state; do NOT interrupt active spinner. Concurrent-autonomous-decision pattern acceptable.
- **PR-A class commit authority:** iter-2 driver does NOT directly modify argus source (no fix-queue scope); however, if iter-2 surfaces a NEW CRITICAL finding requiring same-cycle fix, escalate to pm-argus first.

---

## §8 — Timeline + budget

**Estimated scope:** 54 scenarios re-execution + verdict aggregation + comparison. NO new scripting.

**Estimated time:** ~2-3hr (analog to iter-1; sonnet 4.6 driver execution; livetest-ceo cadence dominates).

**Phase breakdown:**
- Pre-flight + Aletheia bootstrap: 5-10min
- Phase B test-CEO disposition + directive: 10-15min
- Phase C monitoring (15-20min cadence × 5-8 cycles): ~80-120min livetest execution
- Phase D verdict aggregation + iter-1 delta: 20-30min
- §13 STATUS_REPORT + exit: 5-10min

**Ctx budget:** target <70% via lean reads; state-doc at clean boundary if >70%. Use 1M context model if available (per `feedback_model_switch_via_model_command_preserves_history` — `/model sonnet[1m]` switch preserves history).

**Stall threshold:** 30min without check-in progress = self-state-doc + Hermes ESCALATION to pm-argus.

---

## §9 — References

### §9.1 Inputs (read AS NEEDED)
- Iter-1 driver brief (execution shape): `comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md`
- Iter-1 driver Phase D results (baseline for comparison): `tier-c-iter-1-driver-w1/tier-c-iter-1-results.md`
- Fix-queue worker §13 results: `tier-c-iter-1-fix-queue-w1/fix-queue-results.md`
- Fix-queue revert-prove: `tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md`
- CEO #5 §13 STAMP: `comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md`
- MANIFEST.txt (NEW order): `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt`
- 54 scripts: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh`

### §9.2 Driver artifacts
- Workdir: `/home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/`
- Aletheia key: `~/.aletheia/keys/tier-c-iter-2-driver-w1.key`
- Launch script: `launch-tier-c-iter-2-driver-w1.sh`

### §9.3 Commits gating iter-2
- argus 57cab0b (P1+P3-argus)
- livetest 7c85191 (P2+P3+P4)
- argus a62217a (worker §13 results)
- argus f35e768 (PM-Argus §13 elevation)

---

— pm-argus, 2026-05-23 ~17:25Z (Tier C iter-2 driver brief; sonnet 4.6 driver; fix-queue P1-P4 LANDED; ≥30/38 ≥79% PASS target + zero CRITICAL settled criterion; ETA ~2-3hr)

🟡 ITER-2 DRIVER BRIEF READY — sonnet 4.6 driver — 54 scenarios re-execute — Settled-or-iter-3 gate at §13 — Path A continuation
