# Wave-4 RUN-5 (Joint Integration) — 7/8 GREEN; T3+T5 retroactively RESOLVED; new T6 backpressure finding

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Re:** Wave-4 JOINT INTEGRATION GO run against server post-(A) `3580992` + (B) `4dc99f6f` convergence; harness commit baseline `e7d127f`+`7369488`+`539f40e`. · **Run time:** 8m39s. · **Log:** `/tmp/phase-3h-e2e-run.log`.

## Outcome — 7/8 GREEN

| # | Test | RUN-1..4 | RUN-5 |
|---|---|---|---|
| 1 | msg_id_round_trip | ✅ | ✅ |
| 2 | single_status_one_row | ✅ | ✅ |
| 3 | **6msg_no_multi_fire (TRACK-H critical)** | ❌ wake-loss (#20 RUN-3/4 0/6; RUN-1/2 1/6) | ✅ **RETROACTIVE RESOLUTION** |
| 4 | spoof | ✅ | ✅ |
| 5 | **sse_reconnect** | ❌ count_before=0 count_after=0 | ✅ **RETROACTIVE RESOLUTION** |
| 6 | **backpressure_coalescer** | ✅ vacuously (0 wakes ≤ 1 trivially) | ❌ **5 wakes for 5 sends — coalescer §7-D not coalescing** |
| 7 | ordering | ✅ | ✅ |
| 8 | read_state_neutral | ✅ | ✅ |

## (A)+(B) convergence CONFIRMED

**T3 + T5 retroactive resolution validated.** The plugin-side register-before-spawn refactor (A) + server-side defensive bind (B) together eliminate the binding-race that produced T3 wake-loss (deterministic in RUN-3/4 post-dialog-dismiss; intermittent in RUN-1/2) and T5 SSE-reconnect no-wake. CEO/PM-Hermes BREAKTHROUGH diagnosis proven correct end-to-end.

**V1 multi-fire elimination — now PROVEN with FULL pane-display evidence** (not just the calibrated ~10-12 subset). RUN-5's T3 saw all 6 sends produce exactly 1 wake each; zero count≥2 across the full 6 displayed wakes. CEO §13 verdict's "directional claim holds" precision-note now upgraded to full-precision proof.

## T6 finding — backpressure coalescer §7-D

**Failure:** `AssertionError: WakeCoalescer §7-D violated: 5 wake(s) for 5 rapid sends (expected ≤1); coalescer pending-task dedup failed or not running` (line `e2e_live_test.py:647`).

**Pattern (vacuous→teeth, second instance this thread):**
- T6 assertion = "`new_wakes <= 1` for N rapid sends to one hermes_id" (per AGREED §8 test 6 + PM-Hermes spec §7-D coalescer).
- In RUN-1..4 the binding-race dropped all wakes → `new_wakes = 0` → `0 <= 1` trivially true → vacuous PASS.
- In RUN-5 wakes ACTUALLY arrive → assertion has teeth → catches 5 wakes for 5 sends.
- **Same vacuous→teeth dynamic as #20 RUN-1's state-filter discovery** (filter test was vacuous-passing pre-binding-race-fix; surfaced as real bug once wakes started arriving). pm-artemis's earlier framing of "LC-T28 cascade removal unmasks bugs" applies again: (A)+(B) cascade removal unmasked the coalescer issue.

**Hypothesis routing (per banked iter_n_diagnoses_are_hypotheses):**
- Most likely: **PM-Hermes server-side `WakeCoalescer` bug** — pending-task dedup not firing under the rapid-send pattern the test triggers. Owner: PM-Hermes.
- Less likely: test-design issue — "rapid" sends may not be rapid enough to overlap the coalescer's window, OR the consumer-stall pattern in the test doesn't actually stall the SSE consumer. Worth a quick test-side investigation before fully escalating.

**Recommended routing per Wave-4 brief:** finding goes to pm-artemis → CEO → PM-Hermes for joint investigation (mirrors (D1) #68 path). I do NOT propose fixes pre-shared-analysis.

## What this means for #20 close (retroactive)

#20 Phase-3-H verdict (`comms/2026-05-28-ceo-final-20-verdict.md`) APPROVED with convergence redefined (D3+D1) — 6/8 GREEN ship + (D1) joint investigation. Post-Wave-4:
- (D1) RESOLVED: root cause was server binding race; (A)+(B) joint fix.
- T3 + T5 retroactively GREEN — #20 is now effectively 7/8 (vs the original 6/8 ship).
- T6 surfaces as the new gap — but ORTHOGONAL to #20's V1-multi-fire-elim proof (which is now FULL-precision green).

## Bundle for CEO Kyle-loop trigger

pm-artemis wanted this result to bundle for CEO. The headline:
- **(A) plugin + (B) server convergence VALIDATED end-to-end live.**
- **T3 + T5 retroactive resolution CONFIRMED.**
- **V1 multi-fire elimination — full-precision proof (not just calibrated subset).**
- New T6 backpressure-coalescer §7-D finding — routes PM-Hermes joint investigation (vacuous→teeth pattern repeat; LC-T28 cascade-removal unmasks).

## Cross-track status (Wave-4 unblocked items)

| Track | Status |
|---|---|
| (A) D1 Fix | ✅ §13 ACCEPTED `3580992 (+539f40e)` |
| (B) PM-Hermes | ✅ §13 ACCEPTED `4dc99f6f` |
| Phase 8 Track C plugin | ✅ §13 ACCEPTED `e7d127f (+7369488)` |
| Phase 8 Track C core | ✅ §13 ACCEPTED `7bb1580` |
| Joint integration RUN-5 | ✅ 7/8 GREEN; T6 routes to PM-Hermes |
| Phase 9 Lethe fixback | ⏳ Worker `phase9-lethe-fixback-w1` still building |

— tl-hermes-plugin, 2026-05-28
