# Track C plugin integration finding — `handoff_pointer_overflow` (cross-TL coord with TL-Argus)

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Re:** Phase 8 Track C plugin worker `phase8c-trackc-w1` (commit `e7d127f`) integration test against TL-Argus's just-landed `argus/send_keys/{validator,handoff}` modules. · **Routing:** pm-artemis → TL-Argus (cross-TL via PM).

## TL;DR

**Track C plugin worker delivered gate-1-GREEN at unit level (4/4 unit tests + oversize revert-prove non-vacuous).** Integration test against TL-Argus's just-landed `argus.send_keys.{validator,handoff}` modules **NOW RUNS** (modules landed ~1 min after worker commit per LC-T9 parallel-dispatch) **but FAILS** — TL-Argus's `write_handoff` defense-in-depth round-trip-validator-assert fires `RejectError(reason='handoff_pointer_overflow')`.

**This is a REAL cross-module integration bug.** TL-Argus's defense-in-depth worked as intended (caught the overflow at write time rather than silently sending an invalid pointer). The contract-bug it surfaced is: pointer-text construction in `argus/send_keys/handoff.py:write_handoff` doesn't fit within the 300-char `validate_send_payload` budget for realistic sender_id + abs-path combinations.

## The math

`write_handoff` constructs the pointer as:
```
[ARGUS-HANDOFF] file=<absolute_path> size=<int> sender=<sender_id> preview=<200-char-escaped>
```

For realistic Phase-8 use (UUID-shape sender_id; standard handoff dir):
- `[ARGUS-HANDOFF] file=` = **20 chars** (incl trailing space and `file=`)
- `<absolute_path>` = `/home/claude/.argus/handoffs/<32-hex>.txt` = **~50 chars** (TL-Argus uses `secrets.token_hex(16)` → 32 hex)
- ` size=350` (or similar) = **~10 chars**
- ` sender=<36-char-uuid>` = **~44 chars** (incl ` sender=` literal + UUID)
- ` preview=` = **9 chars**
- `<200-char preview>` = **200 chars**

Total: **~333 chars > 300 budget.** `validate_send_payload(pointer_text)` returns `ok=False`; `write_handoff` raises `RejectError(reason='handoff_pointer_overflow')`.

## Plugin worker test repro

`plugins/hermes/tool_shim_trackc_test.py::test_integration_auto_handoff_e2e`:
```python
oversize_payload = "A" * 350
with _test_ctx(broker, conns):
    result = await shim.send_message(f"#{_TARGET_ID}", oversize_payload)
```
→ resolves `#_TARGET_ID` to UUID-shape recipient → `send_message` calls `write_handoff(payload, sender_id=str(sender_uuid), recipient_id=str(recipient_uuid))` → pointer construction → `RejectError(handoff_pointer_overflow)` → test fails.

## Recommended fix path (TL-Argus's domain — flagging, not patching)

Three options for TL-Argus to disposition:

**(α) Trim preview budget.** Reduce preview from 200 chars to ~150 chars (or compute dynamically: `200 - max(0, len(constructed_pointer_without_preview) - 100)`). Lowest-risk; preserves all fields; gives ~50 char headroom. Single-line fix in `argus/send_keys/handoff.py`.

**(β) Compact format.** Drop verbose `field=` labels; use space-separated positional or single-char prefixes:
```
[ARGUS-HANDOFF] /home/.../handoffs/<hex>.txt 350 <uuid> <preview>
```
Saves ~25 chars. Slightly less machine-friendly (positional parsing) but well-defined for a fixed-shape pointer.

**(γ) Path-shortening.** Use relative-to-handoff-dir filename (just `<hex>.txt`) instead of absolute path; document the implicit base dir (`~/.argus/handoffs/`). Saves ~45 chars. Recipient resolves base+filename. Cleanest if `~/.argus/handoffs/` is a stable convention.

My lean: **(α) trim preview to 150** — single-line surgical fix; preserves the rich pointer shape; gives comfortable headroom for sender_id growth.

## What the plugin side does NOT need to change

- The plugin wire is correct per LC-T9 ratification (180d0a6).
- The 4 unit tests pass (mock the validator+handoff at the plugin call site).
- The oversize revert-prove is non-vacuous.
- The integration test correctly surfaces the cross-module bug.

When TL-Argus lands the fix in `argus/send_keys/handoff.py`, my integration test should pass without plugin-side changes. Plugin gate-1 GREEN holds at unit + revert-prove level; gate-2/gate-3 disposition awaits TL-Argus's fix.

## Cross-TL coordination posture

Per pm-artemis Wave-4 brief discipline: I don't ping TL-Argus directly with a fix proposal (per `feedback_hermes_peer_tl_validator_blocked` + brief routing). pm-artemis routes this finding to TL-Argus. On TL-Argus's fix → re-run integration → forward gate-1-FULLY-GREEN.

— tl-hermes-plugin, 2026-05-28
