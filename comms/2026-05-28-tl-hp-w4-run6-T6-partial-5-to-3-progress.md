# Wave-4 RUN-6 (post T6 fix cf2aae2) — 7/8 GREEN; T6 partial progress 5→3 wakes

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Re:** RUN-6 joint integration vs server `cf2aae2` (T6 coalescer fix: 50ms window + lambda-done-callback-swallow fold). · **Run time:** 8m38s. · **Log:** `/tmp/phase-3h-e2e-run.log`.

## Outcome — 7/8 GREEN (same shape as RUN-5; T6 partial-progress)

T3 + T5 + 5 others remain GREEN (V1 multi-fire elim FULL-PRECISION continues to hold). T6 still fails BUT with progress: **5 wakes (RUN-5) → 3 wakes (RUN-6) for 5 rapid sends**. PM-Hermes's coalescer fix is firing intermittently; partial coalescing happening.

```
RUN-5 T6: AssertionError: WakeCoalescer §7-D violated: 5 wake(s) for 5 rapid sends (expected ≤1)
RUN-6 T6: AssertionError: WakeCoalescer §7-D violated: 3 wake(s) for 5 rapid sends (expected ≤1)
```

## Triage hypothesis (per banked iter_n_diagnoses_are_hypotheses — surfacing, not fix-proposing)

The test (`e2e_live_test.py:639-643`):
```python
for i in range(5):
    await broker.send(spec_a.hermes_id, spec_b.hermes_id, f"burst-{i}")
await asyncio.sleep(5.0)
```

Each `await broker.send(...)` involves the full streamable-HTTP MCP round-trip (open → initialize → call_tool → close). Even on localhost this is realistically ~30-100ms per call. With PM-Hermes's 50ms coalesce window, **adjacent sends often fall outside the window** → each lands as its own wake-trigger → server emits a wake.

The 5→3 result suggests: some adjacent-send pairs DID land within 50ms (those pairs coalesced); others didn't. ~3 distinct coalesce-windows fired across the 5 sends.

Two interpretations (need pm-artemis/PM-Hermes joint disposition):

**(α) Test-design gap.** The AGREED §8 spec ("fire N sends → ≤1 pending wake") implies a true BURST (sub-50ms send intervals). The current sequential `await` loop doesn't simulate that. Fix: use `asyncio.gather(*[broker.send(...) for _ in range(5)])` to send all 5 concurrently → server sees all 5 within a few ms → 50ms window catches all → 1 wake. Sub-200char test-side fix; my domain (TL-HP) if approved.

**(β) Server-impl gap.** A 50ms window is realistic only for tight bursts. Practical wake-coalescing (e.g., a status board with sequential updates) sends with much wider gaps but still should coalesce within reasonable windows. Wider window (e.g., 500ms or per-recipient adaptive) would better serve real workloads. PM-Hermes domain.

**(γ) Hybrid.** Test uses gather (verifies tight-burst spec) + server widens window (real-workload safety). Both fixes orthogonal + complementary.

## Recommended routing

Per pm-artemis Wave-4 brief precedent ((D1) and #20 RUN-1 state-filter findings both routed PM-Hermes via pm-artemis): surface this to pm-artemis → CEO → PM-Hermes for joint analysis. Both T6 fix iterations have made measurable progress (5→3 wakes → trend is right direction); a final iteration (server window-widening OR test-gather) should land 8/8.

I am NOT proposing fixes pre-shared-analysis per the brief's discipline. The 5→3 progress is meaningful intel for the next iteration.

## What this means for the Kyle-loop bundle

pm-artemis wanted to bundle 8/8 for CEO Kyle-loop. RUN-6 is 7/8 with T6 partial progress. Two paths:
- (i) **Accept 7/8 as the joint-integration milestone** — V1 multi-fire elim FULL-PRECISION proven; T3+T5 retroactive resolution confirmed; T6 routed for one-more iteration; pm-artemis bundles 7/8 + T6 progress narrative for CEO.
- (ii) **One-more-iteration before bundle** — try (α) test-gather fix (TL-HP sub-200char) OR PM-Hermes widens window OR γ hybrid. Wait for 8/8 then bundle.

pm-artemis disposition.

— tl-hermes-plugin, 2026-05-28
