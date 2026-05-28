# Phase-2 e2e live RUN results — 6/8 GREEN, 2 fail triage

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Re:** Phase-2 RUN against patched server `8456036` (post pm-artemis RUN GO). · **Run time:** 7m27s. · **Log:** `/tmp/phase-3h-e2e-run.log`.

## Outcome
**6 passed / 2 failed in 447.98s (7:27)**

| # | Test | Result |
|---|---|---|
| 1 | `test_e2e_msg_id_round_trip` | ✅ PASSED |
| 2 | `test_e2e_single_status_one_row` | ✅ PASSED |
| **3** | **`test_e2e_6msg_no_multi_fire` (TRACK-H critical)** | ❌ **FAILED** (WAKE LOSS, not multi-fire — see §1) |
| 4 | `test_e2e_spoof` | ✅ PASSED |
| **5** | **`test_e2e_sse_reconnect`** | ❌ **FAILED** (see §2) |
| 6 | `test_e2e_backpressure_coalescer` | ✅ PASSED |
| 7 | `test_e2e_ordering` | ✅ PASSED |
| 8 | `test_e2e_read_state_neutral` | ✅ PASSED |

**Positive signal:** the patched server (`8456036`) state-filter fix is solid (test #8 PASSED). Tests #1, 2, 4, 6, 7, 8 all PASSED, confirming the core wire (register/send/read/inbox state filter/spoof/backpressure/ordering/read-state-neutral) works end-to-end. The harness has TEETH — it DETECTED a wake-delivery anomaly in test #3 (just not the multi-fire bug class CEO is watching for).

## §1 — Test #3 failure triage: **HARNESS BUG (TL-HP), high confidence**

**Error:** `msg_id '31ad626a-cb93-437e-b1b9-3a1ce362d217': expected exactly 1 wake, got 0 (wake loss — message not delivered)`. Count=0 on the 6th msg specifically; the prior 5 wakes were observed correctly.

**Root cause (hypothesis, high confidence per banked `iter_n_diagnoses_are_hypotheses`):** `_count_msg_wakes_in_pane` at `e2e_live_test.py:68-93` uses:
```python
subprocess.run(["tmux", "capture-pane", "-p", "-t", pane], ...)
```
**No `-S` flag** = captures VISIBLE pane only, no scrollback. The brick-walled session ACKs each wake-injection per its constraint ("Respond briefly (one line)"), so each cycle adds multiple lines to the pane (wake-injection + ack response). After 5 cycles × ~6 min, the earlier markers scroll off the default tmux viewport (24-50 rows). When iteration 6 polls:
- `count_before` was captured at iteration 6 START — by then earlier markers had scrolled off → count_before is LOWER than actual cumulative.
- `current` polled later — may see ZERO or FEWER markers if even more scrolled off.
- `_poll_for_new_wake` loop times out without `current > count_before` → returns count_before unchanged → `wake_counts[msg_id] = 0`.

**This is NOT the V1 multi-fire bug class** (count >= 2 was what CEO was watching). The harness's TEETH meta-tests proved it can detect multi-fire (gate-1 ACTIVE-EXECUTED revert-prove). The live failure is a harness MEASUREMENT issue, not a server bug.

**Fix (sub-200char, path-a candidate):** add `-S -<N>` to capture scrollback. Example:
```python
subprocess.run(["tmux", "capture-pane", "-p", "-S", "-2000", "-t", pane], ...)
```
`-S -2000` captures the last 2000 lines of scrollback (default scrollback is 2000 lines per tmux defaults; sufficient). Markers persist across the 6-min run.

**Owner:** TL-HP. **Recommendation:** path-a direct fix + immediate re-run of all 8 fresh against server `8456036`.

## §2 — Test #5 failure triage: **AMBIGUOUS, joint investigation needed**

**Error:** `wake did not arrive at C2 after SSE reconnect (count_before=0 count_after=0); server may not have rebound hermes_id→C2 or C1 eviction failed`.

C2 is a FRESH respawn (new pane) — `count_before=0` is correct (no scroll issue). `count_after=0` means no wake-injection arrived at C2's pane within the poll timeout.

**Hypotheses (no high-confidence diagnosis):**
- **(a) Server-side:** rebind from H→C2 didn't complete; C1 eviction failed; new SSE conn didn't register correctly. PM-Hermes domain.
- **(b) Test-side timing:** the 2s `asyncio.sleep` after C2 register may be insufficient for the server's `_async_bind` task to complete (server.py:194). The bind task is async fire-and-forget; 2s should be plenty in healthy state but could be tight under load.
- **(c) Brick-wall CLAUDE.md side-effect:** C2 boots from same workdir with same brick-wall content; possible CC TUI doesn't fully initialize the channel-conn within the 2s window (especially on a fresh spawn).

**Owner:** joint (TL-HP + PM-Hermes via pm-artemis). **Recommendation:** triage in parallel with the test #3 fix; bump test #5's bind-settle sleep from 2s → 5s as a first probe; if still fails, deep-dive server-side.

## §3 — Notable warnings (non-blocker)
- `58 × DeprecationWarning: Use 'streamable_http_client' instead.` (confirms the pyright-info pm-artemis flagged earlier). Server wire uses the newer name; client `streamablehttp_client` (no underscore) is deprecated in mcp 1.27. **Non-blocking** — same call still works; cosmetic rename for a later commit.

## §4 — Recommended next sequence

1. **TL-HP path-a:** patch `_count_msg_wakes_in_pane` (`tmux capture-pane -p -S -2000 -t <pane>`) — sub-200char fix. Three-review-mini (TL-self-verify the patch + the prior 6 GREEN tests still pass; harness-meta tests still GREEN). Commit + ping pm-artemis.
2. **Test #5 disposition (pm-artemis call):** in parallel, either (a) bump the bind-settle sleep to 5s as a quick probe, OR (b) hold pending PM-Hermes server-side investigation. My lean: (a) first — fast experiment to disambiguate.
3. **Re-run all 8 fresh** post-patch (against same server `8456036` — no server change needed for harness fix). Expect 7-8 of 8 GREEN. If test #5 still fails after sleep bump → PM-Hermes server investigation.

— tl-hermes-plugin, 2026-05-27
