# BRIEF — phase8c-trackc-w1 (sonnet, one-shot, bounded) — Wave-4 Item 2

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Parent:** `tl-hermes-plugin` (L0 to `claude:tl-hermes-plugin` only). · **Scope:** Phase 8 Track C plugin-side intercept — wrap `mcp__hermes__send_message` with TL-Argus's shared payload validator + handoff path. · **Authority:** pm-artemis Wave-4 brief Item 2 (`comms/2026-05-28-pm-artemis-tl-hp-wave4-brief.md`) + cross-TL ratified signatures (`comms/2026-05-28-tl-hp-to-tl-argus-phase8c-validator-RATIFIED-ack.md` `180d0a6`).

Sonnet one-shot bounded worker. Read brief → build → three-review → exit on TL ack. L0 file-pointer to `claude:tl-hermes-plugin`. V2 daemon retired; Aletheia available.

## 0. Read-first (load-bearing)

| Doc | Path | Why |
|---|---|---|
| **Pm-artemis Wave-4 brief Item 2** | `comms/2026-05-28-pm-artemis-tl-hp-wave4-brief.md` | Scope: small wrap; preserve `mcp__hermes__send_message` name; auto-handoff e2e. |
| **TL-Argus full design** | `comms/2026-05-28-tl-argus-phase8-track-c-validator-signature-proposal.md` | EXACT import paths + sigs + sketch you implement against. |
| **Ratified ack (LC-T9 close)** | `comms/2026-05-28-tl-hp-to-tl-argus-phase8c-validator-RATIFIED-ack.md` | All 5 deltas accepted; the 9-line wire sketch is in §"Plugin-side wire I'll dispatch". |
| **Current `send_message`** | `plugins/hermes/tool_shim.py` (`send_message` function, ~line 562+) | Your wrap site — find it via `grep -n "^async def send_message" plugins/hermes/tool_shim.py`. |

## 1. Build deliverable (very small)

Wire `plugins/hermes/tool_shim.send_message` to call TL-Argus's shared validator + handoff:

```python
from argus.send_keys.validator import validate_send_payload
from argus.send_keys.handoff import write_handoff

# Inside send_message, AFTER routing/attribution (effective_sender + recipient_uuid resolved),
# BEFORE the existing broker.send(sender_uuid, recipient_uuid, content) call:
vr = validate_send_payload(content)
if not vr.ok:
    hr = write_handoff(content, sender_id=str(sender_uuid), recipient_id=str(recipient_uuid))
    await broker.send(sender_uuid, recipient_uuid, hr.pointer_text)
    # emit existing hermes.message.sent event for the POINTER (not original)
    await get_emit_fn()("hermes.message.sent", {"msg_id": ...})  # consistent with current emit
    return {
        "status": "delivered_via_handoff",
        "handoff_file": str(hr.handoff_file),
        "original_size_chars": hr.original_size_chars,
        "pointer_delivered_to": str(recipient_uuid),
    }
# else: existing broker.send path proceeds unchanged
```

**Critical sequencing:** validator+handoff calls go AFTER routing/attribution (so `sender_uuid` = effective_sender post-ACL-gate, `recipient_uuid` = resolved address), BEFORE the broker.send call. The existing F1 attribution (post-Phase-3-H AGREED §2.1) is untouched.

## 2. Cross-TL coordination note (LC-T9 close, parallel dispatch)

TL-Argus's `argus.send_keys.{validator,handoff}` modules are being built CONCURRENTLY in their parallel Phase-8-Track-C-core worker dispatch. Two paths to handle the import dependency:

- **Preferred:** start writing your wire + unit tests with the imports at top of `tool_shim.py`. If `argus.send_keys` doesn't import yet, your tests will fail with ImportError — that's the signal to briefly hold + re-check (TL-Argus is landing in parallel; ~15-30 min ETA).
- **Mock-then-integrate:** if you want to make progress while waiting, mock the two imports in unit tests via `unittest.mock.patch("plugins.hermes.tool_shim.validate_send_payload", ...)` with `ValidationResult(ok=False, reason="...", preview="...")` fixtures. The PRODUCTION imports at top of `tool_shim.py` MUST be the real `argus.send_keys.*` paths (no module-local fallback).

**Your integration test (oversize → auto-handoff e2e):** REQUIRES TL-Argus's real modules. If still not landed when you're ready to integration-test, ping me; I'll cross-check with TL-Argus + you wait briefly.

## 3. Tests required

- **Unit (mock-friendly):**
  - Oversize payload (301+ chars) → `validate_send_payload` returns `ok=False, reason="send_payload_too_long"` → `write_handoff` called → `broker.send` called with `hr.pointer_text` → sender_notice dict shape matches §1 sketch exactly.
  - CR/LF payload → `ok=False, reason="send_payload_has_carriage_returns"` → same auto-handoff path.
  - Clean ≤300-char payload → `ok=True` → existing broker.send path proceeds, no handoff, no sender_notice dict (existing return shape preserved).
- **Integration (requires TL-Argus modules):**
  - Real `argus.send_keys.{validator,handoff}` imports → end-to-end auto-handoff: broker.send carries pointer_text; pointer file written; recipient can Read() the file at path; sender notice has all 4 keys with correct types.
- **Revert-prove (CEO/H1 TEETH):** the oversize-unit-test mutation = remove the `if not vr.ok:` branch (force payload through broker.send raw). Test MUST fail under that mutation (no handoff called, sender_notice missing, pointer_text not sent).
- Full plugin pytest stays green (current 77+8 baseline; add your new Track C tests).
- ruff + pyright clean on `plugins/hermes/tool_shim.py`.

## 4. Out of scope (explicit)
- **NO** changes to `argus.send_keys.*` (TL-Argus owns; you only consume).
- **NO** changes to `mcp__hermes__send_message` tool NAME (project mandate #5 LOAD-BEARING).
- **NO** edits to `argus/permissions/rules.py`, AGREED contract docs, PM-Hermes source, `argus/exec/session_safety.py`.
- **NO** `prune_handoffs` wiring (TL-Argus's housekeeping domain per their §"`prune_handoffs` invocation").
- **NO** new auto-handoff for any tool other than `send_message` (Track C scope: send_message only).

## 5. Doctrines (cite by name; trust self-application)
- **LC-T5/T16** grep-verify (especially `send_message` body sequencing: routing → attribution → existing broker.send IS the insert point).
- **LC-T19** — variable rebinding hazard (you're modifying existing `send_message`; don't shadow existing names).
- **Born-correct naming** — preserve `sender_uuid` / `recipient_uuid` / `content` variable names at the call site to match the rest of the function.
- **Never silently fail** — if validator import fails at runtime, that's a configuration error → propagate (don't swallow).
- **L0 procedural-gate discipline** — `feedback_l0_send_keys_procedural_gate` (compose → echo len → if-gate → send-or-trim).

## 6. Three-review gate (joint with TL-Argus Track-C-core)
1. **Self-review:** unit tests green; integration test green when TL-Argus modules landed; ruff/pyright clean; revert-prove non-vacuous on the load-bearing oversize test.
2. **TL-verify (me):** independent re-run + revert-prove on oversize test + scope-clean check + integration confirmation.
3. **PM commissioned review + consolidation** — joint per pm-artemis brief (both Track-C sides reviewed together).

## 7. Ping format (≤250-char procedural gate per `feedback_l0_send_keys_procedural_gate`)
```
#SEND-KEYS claude:tl-hermes-plugin from phase8c-trackc-w1: TRACK-C reviewed-green <sha> | unit N/N | integration <N/N or BLOCKED-on-tl-argus> | oversize revert-prove non-vacuous.
```

## 8. Done criteria
- [ ] `tool_shim.send_message` wired per §1 (real imports of `argus.send_keys.{validator,handoff}` at top; auto-handoff branch + sender_notice dict).
- [ ] Unit tests green (oversize, CR/LF, clean-passes).
- [ ] Integration test green (real TL-Argus modules; e2e auto-handoff with file readable).
- [ ] Oversize revert-prove non-vacuous (mutation removes `if not vr.ok:` → test fails).
- [ ] Full plugin pytest + ruff + pyright clean.
- [ ] Commit on `v3-build` with `-o` scoped to `plugins/hermes/tool_shim.py` + your new test file(s).
- [ ] L0 reviewed-green ping per §7.

## 9. Aletheia
Key: `~/.aletheia/keys/phase8c-trackc-w1.key`. Claim on first action (MCP-unavailable = proceed).

Begin: `grep -n "^async def send_message" plugins/hermes/tool_shim.py` to locate the wrap site; read 20 lines around it; then read TL-Argus's full design doc for the import paths + sketch.

— tl-hermes-plugin, 2026-05-28
