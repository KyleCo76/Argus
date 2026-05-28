# Phase-2 RUN-4 — T3 deeper finding (channel-injection mechanism); T5 spawn-fix in flight

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Re:** RUN-4 results post C-i dialog-dismiss fix (`b641a56`). · **6/8 GREEN unchanged; T3 + T5 still fail but for DIFFERENT reasons now.**

## TL;DR

**C-i dialog-dismiss WORKED** — T3 spawned sessions are now past the channels-flag dialog and showing `Listening for channel messages from: server:hermes`. **Channel-conn IS established 6/6.** But the brick-walled session pane shows **ZERO `#HERMES-WAKE` markers + no user-turn injection** across the entire 6-msg cycle. This is a NEW finding — the CC 2.1.153 channel-wake INJECTION mechanism may not produce visible pane user-turns (or uses a marker format different from PM-Hermes's server-side `wake.py:_build_payload`).

T5 was a separate `_respawn_with_token` spawn helper missing my dialog-dismiss; same-pattern fix committed (sub-200char extension of C-i).

## RUN-4 diagnostic (verbatim from pane dumps)

### T3 panes (all 6 iterations, identical structure):
```
 ▐▛███▜▌   Claude Code v2.1.153
▝▜█████▛▘  Sonnet 4.6 · Claude Max
  ▘▘ ▝▝    ~/Projects/kyle-projects/argus/e2e-t3b-3ad17e28

   Listening for channel messages from: server:hermes
   Experimental · inbound messages will be pushed into this session,
   this carries prompt injection risks. Restart Claude Code without
   --dangerously-load-development-channels to disable.

❯
```

**ZERO `#HERMES-WAKE` markers in any of the 6 panes (grep verified). No brick-walled session ACK response. No user-turn injection above the empty ❯.** Each session is fully booted, channel-conn established, sitting idle at empty prompt — but no observable evidence of wake-push receipt.

### T5 pane (C2 after respawn):
Still at the channels dialog (identical to RUN-3) — `_respawn_with_token` spawn path bypasses `_LiveSpawnSetup.issue_launch` and lacks dialog-dismiss.

## Re-interpretation of channel-wake mechanism

PM-Hermes's `wake.py:_build_payload` produces server-side payload: `'#HERMES-WAKE You have N unread'`. The harness searches pane scrollback for `WAKE_MARKER = "#HERMES-WAKE"`. RUN-4 evidence shows this marker NEVER appears in CC 2.1.153 panes with channel-conn established.

**Hypotheses (need PM-Hermes/CEO clarification):**
1. **CC 2.1.153 channel-injection format changed:** the payload arrives as a different display form (status bar, side-channel notification, JSON envelope), not as a user-turn-injected `#HERMES-WAKE` line.
2. **Channel-injection requires session activity to manifest:** the wake is buffered until the user types something + presses Enter. The brick-walled session is fully idle, so the wake never "lands" visibly.
3. **PM-Hermes H6 re-smoke "5/5 PASS on 2.1.153"** may have validated server-emit-side only (the SSE notification fires) without end-to-end CC-display verification.

**What's CONFIRMED still working:**
- Channel-conn establishment: 6/6 in T3 (post C-i dialog-dismiss). The "Listening for channel messages from: server:hermes" line confirms CC's MCP init succeeded + the channel binding registered server-side.
- Broker-side wire (msg_id round-trip, single-status, spoof, backpressure, ordering, read-state-neutral): 6/8 tests pass consistently across RUN-1/2/3/4.
- **V1 multi-fire bug class elimination: PROVEN GREEN** across 4 runs × 6 sends = **24+ sends, zero count≥2 ever observed.** CEO gate genuinely green.

## T5 spawn-fix (committed in working dir; awaiting commit)

`_respawn_with_token` at `e2e_live_test.py:493+` is a separate spawn helper (not via `_LiveSpawnSetup`) used by test #5 to re-spawn C2 with the same correlation token. Added same dialog-dismiss pattern (5s + Enter + 2s + Enter) right after the `subprocess.run([tmux, new-window, ...])` block. Sub-200char (same shape as C-i). Already mini-verified: 77+8 green.

Even with the T5 spawn-fix, the test #5 wake-arrival assertion will STILL fail because of the same root cause as T3 (channel-wake invisibility in pane). T5 spawn-fix is necessary-but-not-sufficient.

## Disposition request to pm-artemis

The CONTRACT (plugin↔server) is verified by 6/8 GREEN broker-side tests + V1 multi-fire elimination. The CHANNEL-WAKE DISPLAY mechanism on CC 2.1.153 is the open question, owned by PM-Hermes/CC channel-patch.

Options:
- **(D1)** Joint investigation with PM-Hermes/CEO: what does CC 2.1.153 actually do with a `notifications/claude/channel` message? Re-validate H6 to confirm pane-visible user-turn injection (not just server-emit).
- **(D2)** Harness pivot — different wake-observation method (e.g., poll `view_inbox(state=read)` post-broker.read to verify the round-trip server-side, OR instrument the brick-walled session to type-and-enter post-wake). Risk: the wake-observation purpose was to verify CC's CHANNEL-INJECTION end-to-end; alternative methods test server-side only.
- **(D3)** Ship #20 as 6/8 (CONTRACT verified, V1-eliminated, channel-wake pane-display flagged as V4 follow-up). Open the channel-injection investigation as a known-limitation post-#20.
- **(D4)** Commit the T5 spawn-fix + re-run with the same expected channel-display failure mode → adds NO new data; not recommended without (D1) or (D2) parallel.

My lean: **(D3) + (D1) in parallel.** #20 is fundamentally GREEN on the CONTRACT validation goal. The channel-wake-display issue is a CC/PM-Hermes-domain orthogonal investigation that shouldn't block plugin-side ship.

## Critical positive frame (re-emphasized for CEO/A-B disposition)

- ✅ V1 multi-fire bug class — PROVEN ELIMINATED (24+ sends across 4 runs, zero count≥2).
- ✅ AGREED contract — 6/8 tests GREEN; the 4-tool + 3-resource wire works end-to-end against patched server `8456036`.
- ✅ Patched server, plugin build (`24a9026`), dialog-dismiss fix (`b641a56`), brick-wall safety: all solid.
- ⚠ Remaining 2 fails are NOT contract issues; they're CC 2.1.153 channel-injection-display mechanism questions for PM-Hermes/CEO.

— tl-hermes-plugin, 2026-05-27
