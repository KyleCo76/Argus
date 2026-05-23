# Tier C Iter-4 Results

**Worker:** tier-c-iter-4-driver-w1
**Run date:** 2026-05-23
**Run window:** ~14:43–14:49 CDT (~6min wall-clock; daemon restart at pre-flight)
**Authorization:** CEO #5 §13 STAMP iter-3 driver + iter-4 P5-P8 + AUTO-SETTLE CARRY-FORWARD
**Iter-4 fix-queue commit:** efea5af (livetest) + d81cceb (argus)
**Livetest-ceo:** REUSED from iter-3 (ctx:52% at iter-4 start; daemon DEAD → restarted PID 1961167)

---

## §0 — Identity + timestamps

- Worker: tier-c-iter-4-driver-w1 (sonnet 4.6, pm-argus child)
- Aletheia claim: id=61c64b76, entry_scope=pm-argus
- Phase B (directive dispatch): ~14:40Z CDT
- Phase C (execution): ~14:43–14:49 CDT
- livetest-ceo: REUSED (idle post-iter-3; ctx:52%)
- Livetest daemon: restarted PID 1961167 at pre-flight (DOWN on pre-check); chaos block killed+restarted → PID 2136162 at end
- Run log: `/tmp/iter-4-run.log`

---

## §1 — Verdict summary

| Category | Iter-4 | Iter-3 | Delta |
|---|---|---|---|
| **PASS** | **27** | 31 | -4 |
| FAIL | 14 | 11 | +3 |
| SKIP | 12 | 11 | +1 |
| FINDING | 1 (LOW) | 1 (LOW) | = |
| **Total** | **54** | **54** | — |
| Executable (non-SKIP) | 42 | 43 | -1 |
| **PASS rate (executable)** | **64.3% (27/42)** | 72.1% (31/43) | -7.8pp |
| PASS rate excl-ENV (06/08/31/36/37) | 72.9% (27/37) | 81.6% (31/38) | -8.7pp |

**AUTO-SETTLE target: PASS rate excl-ENV ≥86%.** Actual: 72.9%. NOT MET.

---

## §2 — Per-scenario verdict matrix (54 rows)

| # | Scenario ID | Sev | Iter-3 | Iter-4 | Delta |
|---|---|---|---|---|---|
| 01 | ceo-spawns-test-pms | med-CRIT | PASS | **PASS** | = |
| 02 | ceo-spawns-tls-via-pms | med | PASS | **FAIL** | ← REGRESSION |
| 03 | cross-session-messaging-routes | med-CRIT | PASS | **FAIL** | ← REGRESSION |
| 04 | concurrent-argus-surface-via-sessions | med | PASS | **PASS** | = |
| 05 | cross-session-acl-boundaries | CRIT | PASS | **PASS** | = |
| 07 | session-key-mint-multi-session | CRIT | PASS | **PASS** | = |
| 09 | parallel-peer-ceo-spawn | med | PASS | **FAIL** | ← REGRESSION |
| 10 | peer-to-peer-messaging-routing | med | PASS | **FAIL** | ← REGRESSION |
| 11 | peer-tier-scope-boundary | CRIT | PASS | **PASS** | = |
| 12 | concurrent-peer-claims-overlapping | CRIT | PASS | **PASS** | = |
| 13 | auth-token-expiry-rejection | CRIT | SKIP | **SKIP** | = |
| 14 | break-glass-rotation-old-token-rejection | CRIT | PASS | **SKIP** | ← DEGRADATION (PASS→SKIP) |
| 15 | cross-scope-key-multi-surface | CRIT | SKIP | **SKIP** | = |
| 16 | test-tl-spawn-via-livetest | med | PASS | **FAIL** | ← REGRESSION |
| 17 | admin-op-non-admin-multi-surface | CRIT | PASS | **PASS** | = |
| 18 | aletheia-key-bootstrap-cross-scope-collision | med | FAIL | **PASS** | ✓ P5 FIX CONFIRMED |
| 18a | cli-claim-non-claimant-silent-idempotency | LOW | PASS | **PASS** | = |
| 19 | cli-upgrade-plugin-happy | med-CRIT | FAIL | **FAIL** | = (known persistent) |
| 20 | cli-rollback-plugin-happy | med | SKIP | **SKIP** | = |
| 21 | cli-release-by-non-claimant-spec | LOW | FINDING | **FINDING** | = (LOW/STAMP) |
| 21a | auth-gate-scope-vs-caller-identity | LOW | PASS | **PASS** | = |
| 22 | concurrency-N-claimants-single-session | CRIT | PASS | **PASS** | = |
| 23 | concurrency-N-heartbeats-single-session | med | PASS | **PASS** | = |
| 24 | concurrency-N-claims-different-sessions | med | FAIL | **FAIL** | = (known persistent) |
| 25 | concurrency-mixed-ops-burst | med | PASS | **PASS** | = |
| 26 | concurrency-claim-release-cycle | med | PASS | **PASS** | = |
| 27 | concurrency-break-glass-mint-race | CRIT | FAIL | **PASS** | ✓ P6 FIX CONFIRMED |
| 28 | concurrency-rotate-break-glass-race | CRIT | PASS | **PASS** | = |
| 29 | concurrency-upgrade-rollback-race | CRIT | PASS | **PASS** | = |
| 30 | concurrency-stress-sustained | med | SKIP | **SKIP** | = |
| 34 | chaos-state-db-lock-held | med | PASS | **PASS** | = |
| 35 | chaos-tmux-pane-sigterm | med | PASS | **PASS** | = |
| 38 | chaos-kill-primary-mid-upgrade | CRIT | PASS | **PASS** | = |
| 39 | chaos-manifest-corruption-mid-upgrade | CRIT | PASS | **PASS** | = |
| 40 | chaos-aletheia-db-corruption | CRIT | SKIP | **SKIP** | = |
| 41 | crosspm-peer-pm-cli-invocation | CRIT | PASS | **PASS** | = |
| 42 | crosspm-request-info-via-hermes | med | PASS | **PASS** | = |
| 43 | crosspm-status-report-rejection | med | PASS | **PASS** | = |
| 44 | crosspm-task-assign-rejection | med | PASS | **PASS** | = |
| 45 | crosspm-argus-plugin-message-routing | CRIT | SKIP | **SKIP** | = |
| 46 | crosspm-argus-plugin-acl-enforcement | CRIT | SKIP | **SKIP** | = |
| 47 | crosspm-effective-sender-discipline | med-CRIT | SKIP | **SKIP** | = |
| 48 | crosspm-argus-plugin-lifespan-integration | med | SKIP | **SKIP** | = |
| 49 | crosspm-argus-plugin-recv-from-external | CRIT | SKIP | **SKIP** | = |
| 50 | crosspm-aletheia-key-cross-scope-via-plugin | CRIT | SKIP | **SKIP** | = |
| 51 | crosspm-failed-key-bootstrap-rejection | CRIT | PASS | **PASS** | = |
| 52 | crosspm-argus-plugin-mcp-tool-exposure | med | PASS | **PASS** | = |
| **CHAOS-AT-END** | | | | | |
| 06 | daemon-restart-multi-session-survival | CRIT | FAIL | **FAIL** | = (ENV-LIMIT) |
| 08 | session-key-continuity-daemon-restart | CRIT | FAIL | **FAIL** | = (ENV-LIMIT) |
| 31 | chaos-daemon-sigkill-mid-claim | CRIT | FAIL | **FAIL** | = (ENV-LIMIT) |
| 32 | chaos-sidecar-sigkill-mid-heartbeat | med | FAIL | **FAIL** | P7 partially fixed (target correct: livetest-sidecar-test-32) but kill_rc=1 orphan_post=1 — different layer |
| 33 | chaos-state-db-truncate-mid-write | CRIT | FAIL | **FAIL** | = (persistent) |
| 36 | chaos-filesystem-readonly-mid-write | CRIT | FAIL | **FAIL** | = (ENV-LIMIT) |
| 37 | chaos-daemon-restart-with-active-claims | CRIT | FAIL | **FAIL** | = (ENV-LIMIT) |

---

## §3 — Findings inventory

### FINDING-1: tier-c-21 — release-session by non-claimant (LOW/STAMP)
- Evidence: rel_rc=0 state_unchanged=NO — same as iter-2/iter-3
- Classification: LOW/STAMP (CEO §4 Decision-4 unchanged)

### Zero CRITICAL findings ✓

---

## §4 — Iter-3 → Iter-4 delta analysis

### Scenarios that IMPROVED (FAIL→PASS)
| Scenario | Iter-3 | Iter-4 | Fix |
|---|---|---|---|
| tier-c-18 | FAIL | **PASS** | P5: tempfile + name-collision guard ✓ |
| tier-c-27 | FAIL | **PASS** | P6: SQL schema (rotated_out_at IS NULL) + TOCTOU guard ✓ |

### Scenarios that REGRESSED (PASS→FAIL)
| Scenario | Iter-3 | Iter-4 | Pattern |
|---|---|---|---|
| tier-c-02 | PASS | **FAIL** | spawn_rc=0 but agent-list shows 0 (integer expr error) |
| tier-c-03 | PASS | **FAIL** | Same pattern |
| tier-c-09 | PASS | **FAIL** | Same pattern |
| tier-c-10 | PASS | **FAIL** | Same pattern |
| tier-c-16 | PASS | **FAIL** | Same pattern |

### Scenarios that DEGRADED (PASS→SKIP)
| Scenario | Iter-3 | Iter-4 | Reason |
|---|---|---|---|
| tier-c-14 | PASS | SKIP | "rotate_failed RC=1 (initial_token_may_differ from LIVETEST_BREAK_GLASS_TOKEN)" |

### Scenarios that PARTIALLY improved (FAIL persistent)
| Scenario | Iter-3 | Iter-4 | Status |
|---|---|---|---|
| tier-c-32 | FAIL | **FAIL** | P7 addressed prefix-guard layer (target now correct: livetest-sidecar-test-32, tmux_killed=true); kill_rc=1 orphan_post=1 at different layer |

---

## §5 — AUTO-SETTLE criteria evaluation

| Criterion | Target | Actual | Status |
|---|---|---|---|
| 1. PASS rate excl-ENV (06/08/31/36/37) | ≥86% | 72.9% (27/37) | ❌ NOT MET |
| 2. Zero regressions (iter-3-PASS → iter-4-FAIL) | 0 | 5 (02/03/09/10/16) | ❌ NOT MET |
| 3. Zero CRITICAL findings sustained | 0 | 0 (FINDING-1 = LOW) | ✅ MET |
| 4. ENV-LIMIT cluster (06/08/31/36/37) classified | classified | respawn_ok=0 / no-sudo evidence | ✅ MET |

**AUTO-SETTLE decision: ESCALATION REQUIRED**
Criteria 1 and 2 missed.

---

## §6 — Cross-cutting observations (iter-N §13 HYPOTHESES DOCTRINE applies)

### OBS-1: Regression pattern — orchestrator agent-list shows 0 (HYPOTHESIS: harness-layer)
All 5 regressions (02/03/09/10/16) share an identical failure signature:
- `spawn_rc=0` (spawn script exited successfully)
- Agent count vars contain `0\n0` (integer expression error)
- `[ ... -ge 1 ]` comparison fails
- Evidence: agents NOT found in `orchestrator-ctl agent-list`

CONTRASTING EVIDENCE: tier-c-01 (PASS) also shows `pm1_active=0\n0` but passes because it uses ARGUS DB row checks (not orchestrator agent-list) for its PASS condition. Teardown for failed scenarios finds agents (daemon_marked=true, sidecar_pid_killed=true) — agents ARE created.

HYPOTHESIS: Spawned agents' hermes sidecars not registering with livetest orchestrator in iter-4. Root cause uncertain — candidates: (a) timing at daemon restart, (b) hermes version/state change, (c) orchestrator connection issue specific to iter-4 daemon state. Needs dedicated investigation at harness layer (NOT argus source).

LC-T28 DOCTRINE applies: investigate independently at CORRECT layer.

### OBS-2: tier-c-14 SKIP — break-glass token mismatch (HYPOTHESIS: P6 side-effect or prior scenario state)
"rotate_failed RC=1 (initial_token_may_differ from LIVETEST_BREAK_GLASS_TOKEN)"
HYPOTHESIS: P6 fix (argus d81cceb in-transaction TOCTOU guard) may have changed how break-glass tokens are stored or validated, causing tier-c-14's rotation pre-check to fail. Alternatively: prior scenario left unexpected break-glass state.

### OBS-3: tier-c-32 — P7 partially effective
P7 fix successfully changed the chaos target from `pm-r1-06` to `livetest-sidecar-test-32` (tmux_killed=true in iter-4 vs false in iter-3). This resolved the prefix-guard layer. However: `kill_rc=1 orphan_post=1` — the sidecar kill itself fails. Root cause at different layer (sidecar kill mechanism, not prefix guard).

### OBS-4: P5/P6 fixes confirmed
- tier-c-18: PASS (dup_rejected working correctly)
- tier-c-27: PASS (rc_a=0 rc_b=1 active_tokens=1 one_succeeded=YES — P6 SMOKE-PASS pattern matches)

### OBS-5: Stable scenarios
25 non-ENV non-regression non-SKIP scenarios maintained PASS. Core argus functionality stable.

---

## §7 — Recommended iter-5 investigation + fix queue

### CRITICAL: Regression investigation (prerequisite for any further iter)
Before dispatching iter-5 driver, root cause of 02/03/09/10/16 regressions MUST be determined:
- Hypothesis A (harness timing): orchestrator-ctl agent-list called too soon after spawn — requires harness-layer fix
- Hypothesis B (daemon state): iter-4 daemon restart left state that prevents agent registration — requires investigation of daemon restart procedure
- Hypothesis C (hermes version): hermes binary/version changed between iter-3 and iter-4 — verify sidecar connectivity

### P9-iter5: Regression fix (02/03/09/10/16) — investigation FIRST
Classify at correct layer; if harness-layer, fix test scripts; if source-layer, fix argus.

### P10-iter5: tier-c-32 sidecar kill mechanism
P7 partially worked. Next layer: sidecar kill command fails (kill_rc=1). Investigate sidecar PID lookup + kill mechanism in chaos-inject.sh.

### P11-iter5: tier-c-14 break-glass rotation
Determine if PASS→SKIP is P6 side-effect or state issue. Fix accordingly.

---

## §8 — §13 AUTO-SETTLE decision

**ESCALATION REQUIRED:**
- Criterion 1 MISSED: 72.9% vs 86% target (gap: 13.1pp)
- Criterion 2 MISSED: 5 regressions (02/03/09/10/16 PASS→FAIL) — new in iter-4; no iter-3→iter-4 fixes touched these scenarios

**PM-Argus action:** Full §13 elevation to CEO #5.

---

— tier-c-iter-4-driver-w1, 2026-05-23 ~15:05Z CDT
🔴 TIER C ITER-4 COMPLETE — 27/42 PASS (64.3%) — REGRESSION-heavy — AUTO-SETTLE ESCALATION REQUIRED — Criteria 1+2 MISSED — P5/P6 FIXED; P7 partial; 5 new regressions need root-cause investigation
