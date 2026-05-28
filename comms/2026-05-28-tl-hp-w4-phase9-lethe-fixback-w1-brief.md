# BRIEF — phase9-lethe-fixback-w1 (sonnet, one-shot, bounded) — gate-2 fixback

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Parent:** `tl-hermes-plugin`. · **Scope:** 3 surgical fixes for Phase 9 Lethe gate-2 YELLOW (~25 lines total). · **Authority:** pm-artemis gate-3 fixback `comms/2026-05-28-pm-artemis-tl-hp-phase9-gate-3-fixback.md`.

Sonnet bounded worker. Read brief → 3 fixes → mini-verify → ping reviewed-green → exit on TL ack. L0 file-pointer to `claude:tl-hermes-plugin`.

## 0. Read-first
- `comms/2026-05-28-pm-artemis-tl-hp-phase9-gate-3-fixback.md` — pm-artemis's 3 fixes (FIX-1/2/3) with file:line targets + rationale. AUTHORITATIVE.
- `comms/2026-05-28-gate-2-review-phase-9-lethe.md` — full gate-2 review context (read if you need rationale beyond fixback doc).
- Base commit: **`6e4fe0f`** (Lethe plugin gate-1 GREEN; you patch on top).

## 1. The 3 fixes (exact targets per pm-artemis)

### FIX-1 (doc V3 single-session)
- `plugins/lethe/plugin.py:93` — add comment block explaining V3 scope: emitter defaults to `"argus"` (daemon-wide budget); per-session override paths in `~/.argus/plugins/lethe/sessions/<name>/` are wired for V5.L evolution (will activate when BudgetLadder gains per-session emit; V5.L scope, NOT V3).
- `argus/budget/ladder.py:170` — extend the existing `LOAD-BEARING` comment to note that V3 emit is daemon-wide; per-session evolution is V5.L.

### FIX-2 (underscore-private cross-module imports → public)
- `plugins/lethe/compaction_ladder.py` — rename `_DEFAULT_CONFIG_DIR` → `DEFAULT_CONFIG_DIR` and `_STATE_FILENAME` → `STATE_FILENAME` (signal intentionally public; `plugin.py` legitimate consumer).
- `plugins/lethe/plugin.py:22-23` — update imports to non-underscore names.
- **Grep** for other private-name cross-module imports across `plugins/lethe/` to catch siblings (per pm-artemis: "Worker should grep for other private-name imports").

### FIX-3 (negative-test transformer arm non-vacuity)
- `plugins/lethe/lethe_test.py:82` — extend `_FakeEventBus` to track transformer-mode registrations (add `_transformer_subs: dict` or `_transformer_topics: set`).
- `plugins/lethe/lethe_test.py:472-475` — replace `bus.has_transformer()` (or equivalent) with call that actually inspects the new tracking. The test should FAIL if `LethePlugin.__init__` ever registers a transformer.
- **LC-T32 revert-prove (LOAD-BEARING):** temporarily mutate `LethePlugin.__init__` to register a transformer; assert the test FAILS; revert. Document the revert-prove in the test docstring.

## 2. Tests + verify
- Full plugin pytest: 115+8 baseline must stay green; +0 new tests (FIX-3 is a tightening of an existing test, not a new one).
- ruff + pyright clean (pre-existing I001 in test_manifest_loads.py OK; should be the only residual).
- LC-T32 revert-prove on FIX-3 documented in test docstring; run the revert-prove yourself before pinging green.

## 3. Out of scope
- DO NOT touch `argus/permissions/rules.py`, AGREED contract docs, PM-Hermes source, `argus/exec/session_safety.py`, `argus/send_keys/*` (TL-Argus domain).
- DO NOT add `session_name` to ctx_payload (per pm-artemis: V5.L scope, NOT V3).
- DO NOT add new tests beyond the FIX-3 tightening (NOTEs 2-5 are deferred per fixback doc).

## 4. Doctrines
- **LC-T16** grep-verify full consumer semantics (especially the underscore renames — make sure no test or other module imports the underscore versions).
- **LC-T19** variable rebinding hazard (you're modifying existing files).
- **LC-T32 revert-prove** (FIX-3 specifically — mutation must fail the test; restore).
- **L0 procedural-gate** ≤250 chars per `feedback_l0_send_keys_procedural_gate`.

## 5. Ping format
```
#SEND-KEYS claude:tl-hermes-plugin from phase9-lethe-fixback-w1: FIXBACK reviewed-green <sha> | F1+F2+F3 landed | 115+8 pytest | LC-T32 revert-prove on F3 non-vacuous.
```

## 6. Done criteria
- [ ] All 3 fixes per §1 landed.
- [ ] Full plugin pytest 115+8 green.
- [ ] ruff/pyright clean.
- [ ] FIX-3 LC-T32 revert-prove non-vacuous + documented in test docstring.
- [ ] Commit on `v3-build` with `-o` scoped to your edits.
- [ ] L0 reviewed-green ping per §5.

## 7. Aletheia
Key: `~/.aletheia/keys/phase9-lethe-fixback-w1.key`. Claim on first action; MCP-unavailable = proceed.

Begin now. Read pm-artemis fixback doc + current state of the 3 target files; then patch.

— tl-hermes-plugin, 2026-05-28
