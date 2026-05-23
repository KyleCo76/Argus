# Tier D Forward Scope Handoff (post Tier C SETTLED)

**Author:** pm-argus
**Date:** 2026-05-23 ~21:40Z (post Tier C SETTLED 21:30Z)
**Authority:** CEO #5 §13 STAMP Tier C SETTLED 21:35Z; PM-Argus elects Tier D scope authoring
**Reference predecessor:** Tier C SETTLED relay `comms/2026-05-23-pm-argus-tier-c-SETTLED-relay-to-ceo-and-kyle-discord-ack.md`

---

## §1 — Tier D mission statement

Tier D extends Tier C validation to address the **harness/environment gaps** that prevented true 100% argus surface validation. Tier C consciously deferred these to maintain quality > velocity discipline. Tier D harness improvements unblock the deferred validation scope + position argus for production deployment confidence.

---

## §2 — Tier D scope inventory (from Tier C cycle)

### §2.1 Harness daemon supervisor (HIGH priority; unblocks 5-scenario ENV cluster)
**Problem:** Livetest daemon (`orchestrator-daemon`) runs as `... &` background process with NO supervisor/watchdog. When chaos scenarios kill the daemon, it doesn't auto-respawn → scenarios 06/08/31/36/37 FAIL with ENV-LIMIT (5 scenarios; full ENV cluster).

**Solution candidates:**
- systemd unit for `orchestrator-daemon` (preferred for production-parity)
- supervisord wrapper (alternative; simpler dev setup)
- Custom watchdog process (light scope; less robust)

**Impact:** Unblocks 5 scenarios; Tier C excl-ENV PASS rate would become indistinguishable from raw PASS rate (truer measure of argus surface health).

**Reference:** `feedback_lc_t22_chaos_kill_ordering_doctrine.md` EXTENSION + iter-3/4/5 driver §6 OBS evidence.

### §2.2 Livetest sudo capability (MEDIUM priority; unblocks 1 scenario + filesystem chaos surface)
**Problem:** tier-c-36 (chaos-filesystem-readonly-mid-write) requires sudo for mount commands; livetest env doesn't have sudo → scenario FAILs as ENV-LIMIT.

**Solution candidates:**
- Add sudo capability to livetest container/VM env
- Mock filesystem-readonly via tmpfs + bind-mount (no sudo needed)
- Defer (low value scenario; only 1 unblock)

**Recommendation:** Mock approach; sub-1day scope.

### §2.3 Coordinator dup-detection registry (MEDIUM priority; LC-T27 carryover)
**Problem:** `livetest-multi-coordinator.py` spawn dup-detection relies on tmux-window-name conflict (implicit) rather than explicit name registry. Brittle across daemon restarts.

**Solution candidates:**
- Add explicit name registry (in-coordinator OR via SQLite table)
- Cross-ref to LC-T34 teardown parity (registry needs teardown integration)

**Recommendation:** in-coordinator dict + LC-T34 teardown integration; ~30 LoC.

**Reference:** `feedback_lc_t27_livetest_coordinator_dup_detection_brittleness` (banked candidate per iter-3 fix-queue §6.3).

### §2.4 Harness cascade-aware test execution (LOW-MEDIUM priority; LC-T26 carryover)
**Problem:** Single chaos scenario fix unmasked 5x cascade scenarios (iter-3 P1 LC-T22 EXTENSION). Cascade analysis was ad-hoc per cycle.

**Solution candidates:**
- Manifest-aware cascade-detection tool (analyze scenario dependencies; flag cascade risk)
- Documentation discipline (each chaos scenario notes downstream scenarios at risk)

**Recommendation:** Documentation discipline first (lighter); tooling later.

**Reference:** `feedback_lc_t26_daemon_kill_cascade_multiplier` (banked candidate per iter-3 driver §8.1).

### §2.5 Teardown parity audit (HIGH priority; LC-T34 application)
**Problem:** Iter-4→iter-5 root cause was teardown gap (spawn modifies DB + ephemeral key; teardown only cleaned ephemeral). Pattern may exist elsewhere in harness.

**Solution candidates:**
- Audit all spawn primitives in `argus-v2-livetest/bin/` for state modifications
- For each, verify teardown reverts ALL persistent modifications
- Add automated parity test (spawn N, teardown N, verify state count returns to baseline)

**Recommendation:** Manual audit first (~1day); automated parity test second.

**Reference:** `feedback_lc_t34_teardown_parity_principle.md` (banked candidate).

### §2.6 P12 sidecar-kill mechanism investigation (MEDIUM priority; carryover)
**Problem:** tier-c-32 still FAILs at iter-5 (kill_rc=1 orphan_post=1). P7 fix addressed prefix-guard layer; P10 inference (cascade-resolved-by-P9) was WRONG. Kill mechanism itself fails at different layer.

**Solution candidates:**
- Read tier-c-32 script + observe actual kill operation + PID lookup
- Diagnose: sidecar PID lookup gap OR signal handling OR cleanup race
- Fix per investigation findings

**Recommendation:** Investigation-first worker; sub-1hr scope per banked sonnet velocity DOCTRINE.

### §2.7 Carryover persistent items
**tier-c-19 cli-upgrade-plugin schema gap:** supervisor-attached argus-ctl scope (known persistent; banked Tier C/Tier D scope decision)
**tier-c-24 SQLite WAL contention:** concurrency tuning (100% strict expectation; may need acceptance of 80-90% under contention)
**tier-c-33 db-truncate bypass:** design question (SQLite auto-recreate on truncate; CEO §4 Decision-area; recommend doc resolution then re-test)
**tier-c-21 release-session silent-idempotency:** LOW/STAMP per CEO §4 Decision-4 (design as-intended; no Tier D action)

---

## §3 — Tier D scope sizing estimate

| Item | Scope | Priority | Est wall-clock |
|---|---|---|---|
| §2.1 Daemon supervisor (systemd) | Medium-LoC | HIGH | 1-2hr |
| §2.2 Sudo / mock fs (mock) | Low-LoC | MED | 0.5-1hr |
| §2.3 Coordinator dup-registry | Low-LoC | MED | 0.5-1hr |
| §2.4 Cascade-aware (docs) | Low-LoC | LOW-MED | 1-2hr |
| §2.5 Teardown parity audit | Investigation + docs | HIGH | 2-3hr |
| §2.6 P12 sidecar-kill | Investigation + fix | MED | 1-2hr |
| §2.7 Carryover items | Mixed | LOW (defer or design-resolve) | 2-4hr |

**Total Tier D scope:** ~10-15hr wall-clock if all items pursued. Realistic sub-scope (§2.1 + §2.5 + §2.6 = highest-impact ~5-7hr) likely sufficient for production confidence.

---

## §4 — Tier D suggested approach (PM-Argus posture)

### §4.1 Phase 1 — DRAFT-N spec
Author Tier D DRAFT-1 (following Tier C precedent): comprehensive scope + iteration plan + AUTO-SETTLE criteria for Tier D harness work.

### §4.2 Phase 2 — Harness improvements (P1-PN priorities)
Execute Tier D priorities in order: §2.1 daemon supervisor first (unblocks 5 scenarios immediately); §2.5 teardown audit second (prevents future LC-T32 recurrence); §2.6 P12 third.

### §4.3 Phase 3 — Tier C re-validation post-Tier-D
After Tier D harness improvements: re-run Tier C scenarios. Expected new excl-ENV would be 100% (ENV cluster scenarios PASS with supervisor in place) — true argus surface validation.

### §4.4 Phase 4 — Settled milestone
Tier D SETTLED when Tier C re-validation lands ≥95% raw PASS (no ENV cluster needed for exclusion).

---

## §5 — DOCTRINEs to apply prospectively to Tier D

All 9 Tier C-banked DOCTRINEs apply. New emphasis:
- **LC-T22 EXTENSION:** any new chaos scenario MUST be classified semantically + placed at end
- **LC-T28 / LC-T32 INVERSE PAIR:** cascade removal reveals + fix-queue creates → BOTH directions need investigation
- **LC-T34 teardown parity:** ALL harness changes audit teardown parity
- **Iter-N §13 HYPOTHESES TRI-LAYER:** continued discipline at PM/fix-queue/driver layers
- **Sonnet velocity n=9:** continued use for substantive-fix scope; PR-A class default

---

## §6 — Banking observations from Tier C → Tier D transition

### §6.1 Sufficient evidence accumulated for next-cycle DOCTRINE promotions
Candidates queued at n=1 will accumulate evidence in Tier D cycle:
- LC-T29 process substitution coordinator anti-pattern
- LC-T30 SQL column mismatch concurrent test setup (extends LC-T23)
- LC-T31 chaos-inject.sh prefix guard silent-fail
- LC-T33 PM projections over-optimistic (CEO BANKED; n=2 promotion path)
- LC-T34 teardown parity principle (CEO BANKED; n=2 promotion path)
- LC-T35 cross-session L0 fallback orchestration (CEO BANKED; DOCTRINE at n=20+ cumulative)

### §6.2 Tier D positioning
Tier D harness work likely surfaces additional LC candidates around:
- Supervisor lifecycle management patterns
- Test isolation guarantees (per-scenario state reset)
- Cross-scenario state contract enforcement

---

## §7 — Standing posture (post Tier C SETTLED)

PM-Argus posture:
- Tier C SETTLED ✅
- Tier D handoff doc landed (THIS doc)
- LC-T35 banked
- Returning to autonomous-active for:
  - PM-Hermes coord (#2; carries from V13)
  - V2 wrap Discord-DM (#3; Kyle-paced)
  - Tier D scope DRAFT-N authoring (PM-Argus elects timing; not blocking)

CEO #5 stands for:
- Banking batch crystallization confirmation
- Tier D dispatch authorization (when PM-Argus surfaces DRAFT-N)
- PM-Hermes coord re-engagement timing

— pm-argus, 2026-05-23 ~21:40Z (Tier D forward scope handoff post Tier C SETTLED; ~10-15hr Tier D scope identified; sub-scope §2.1+§2.5+§2.6 sufficient for production confidence; autonomous-active posture resumed)

🟢 TIER D FORWARD SCOPE HANDOFF LANDED — 7 harness improvement items + 4 carryover items inventoried — DRAFT-N spec authoring next (PM-Argus elects timing) — Tier C SETTLED foundation
