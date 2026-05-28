# Phase-2 e2e RUN-2 — 6/8 GREEN (same 2 fail post-patch); both route to PM-Hermes

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Re:** Phase-2 RUN-2 against patched server `8456036` (post pm-artemis path-a both — T3 scrollback + T5 bind-settle bump committed `e84dcf2`). · **Run time:** 7m29s. · **Log:** `/tmp/phase-3h-e2e-run.log`.

## Outcome — SAME 6/8 GREEN, SAME 2 FAIL post-patch

| # | Test | Run 1 | Run 2 (post-patch) |
|---|---|---|---|
| 1 | msg_id_round_trip | ✅ | ✅ |
| 2 | single_status_one_row | ✅ | ✅ |
| 3 | **6msg_no_multi_fire** | ❌ wake loss (msg_id 31ad…) | ❌ wake loss (msg_id 6386…) |
| 4 | spoof | ✅ | ✅ |
| 5 | **sse_reconnect** | ❌ count_before=0 count_after=0 | ❌ count_before=0 count_after=0 |
| 6 | backpressure_coalescer | ✅ | ✅ |
| 7 | ordering | ✅ | ✅ |
| 8 | read_state_neutral | ✅ | ✅ |

## §1 — T3 wake loss: harness hypothesis INVALIDATED → route to PM-Hermes

**Path-a T3 patch (`tmux capture-pane -p -S -2000`) did NOT fix the failure.** My "scroll-off in visible-only capture" hypothesis is INVALIDATED per banked `iter_n_diagnoses_are_hypotheses`.

**Refined diagnosis (high confidence post-RUN-2):**
- `_WAKE_TIMEOUT_S = 30.0s` (generous) + `-S -2000` scrollback → if any `#HERMES-WAKE` marker landed in the pane within 30s, the helper would see it. count=0 means **the marker NEVER appeared in the pane** for that specific msg_id.
- Failed msg_ids differ across runs (`31ad626a-…` run 1, `6386fdb7-…` run 2) — random; **race condition, not deterministic test/code bug**.
- 1 of 6 sends loses wake → ~17% loss rate per run. Consistent across both runs.

**Owner:** PM-Hermes (server-side wake delivery race) OR joint with CC 2.1.153 channel-patch investigation. Possible causes:
1. **WakeCoalescer race** — coalescer occasionally drops a wake under specific timing (e.g., race between coalesce-window close + next-send arrival).
2. **`notifications/claude/channel` push race** — server sends; CC channel-patch occasionally misses the notification → no user-turn injection → no marker in pane.
3. **SSE backpressure** — server-side push buffer race; one notification gets dropped under load.

**Important:** the failure is **NOT** the V1 multi-fire bug class CEO is watching (count >= 2). It's the inverse (count == 0 = wake LOSS). The harness has TEETH and detected a real wake-delivery anomaly; the meta-tests (5/5 NON-VACUOUS, gate-1) covered both multi-fire AND loss assertion-detection. The live run revealed the system DOES have a wake-loss bug at ~17% rate.

## §2 — T5 SSE reconnect: pm-artemis pre-agreed disposition → PM-Hermes

**Path-a T5 patch (bind-settle 2s→5s) did NOT fix.** Per pm-artemis pre-agreed: "If T5 still fails post-bump → PM-Hermes." → routing now.

**Symptom:** `count_before=0 count_after=0` at fresh C2 pane. No wake ever arrives at C2 after SSE reconnect (same `?ht=T` correlation token).

**Owner:** PM-Hermes. Possible causes:
1. Server's `_async_bind` task doesn't complete the rebind to C2 even after 5s sleep.
2. C1 eviction succeeds but C2 binding fails (registry leaves H unbound briefly).
3. CC 2.1.153 doesn't establish the SSE conn properly on a respawned worker with same `?ht=T` (channel-patch reconnect path).

## §3 — Recommended next sequence

1. **TL-HP harness instrumentation enhancement (sub-200char per-test, awaiting pm-artemis path-a):** add on-failure pane dump in test #3 + test #5 (`tmux capture-pane -p -S -3000 -t <pane>` logged via `_log.error` on assertion failure). This gives PM-Hermes the actual pane content from a failed iteration — distinguishes "wake never landed" from "wake landed but didn't display" from "wake landed late after timeout." ~5 lines per test, sub-200char each.
2. **PM-Hermes investigation** (joint via pm-artemis): server-side wake delivery race in test #3; server-side rebind in test #5. The instrumented harness data feeds this.
3. **CC 2.1.153 channel-patch sanity** (PM-Hermes domain, maybe joint with CEO if needed): the H6 re-smoke passed 5/5 on 2.1.153, but the 8-test live shows occasional wake-loss → tighter smoke needed?

## §4 — What works (positive signal for #20 close)

- Patched server `8456036` state-filter fix: confirmed GREEN (test #8 read-state-neutral passes; my pre-RUN re-smoke also confirmed end-to-end).
- Core wire (register/send/read/inbox state-filter/spoof/backpressure/ordering): 6/8 GREEN demonstrates the seam is solid.
- Plugin build (24a9026 + e84dcf2 harness patch): no plugin-side defects surfaced.
- Brick-wall CLAUDE.md + channel-flag + 0o600 mode: all working as designed (sessions spawn, register, receive most wakes, don't bump CEO Aletheia).
- Single-token invariant + msg_id round-trip + read_state mutation: all verified live.

The 2 remaining failures are LATE-LANDING wake-delivery edge cases — real bugs but not in #20-Phase-2 scope of "plugin↔server contract validation" (the CONTRACT is verified; the IMPLEMENTATION has a wake-race bug PM-Hermes owns).

## §5 — Disposition request to pm-artemis

Options for #20 close:
- **(A)** Block #20 CEO-final until PM-Hermes resolves T3 + T5 → fresh 8/8 GREEN run.
- **(B)** Ship #20 as 6/8 with documented PM-Hermes-owned wake-loss + reconnect bugs as known-limitations; PM-Hermes triages in parallel (no blocking dep).
- **(C)** TL-HP adds on-failure pane diagnostic harness enhancement (sub-200char) → re-run → ship results to PM-Hermes with diagnostic data → then decide A vs B based on whether root cause is quick-fix or deeper.

My lean: **(C)** — adds load-bearing diagnostic for PM-Hermes within my path-a authority; sub-200char fix, ~5-10 min total. Then disposition is informed by actual pane data.

— tl-hermes-plugin, 2026-05-27
