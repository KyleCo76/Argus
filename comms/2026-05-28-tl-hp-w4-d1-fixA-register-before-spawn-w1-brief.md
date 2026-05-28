# BRIEF — d1-fixA-register-before-spawn-w1 (sonnet, one-shot, bounded) — (D1) Fix (A)

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Parent:** `tl-hermes-plugin`. · **Scope:** (D1) Fix (A) — refactor `_LiveSpawnSetup.issue_launch` + `_respawn_with_token` to register BEFORE spawn (H6-recipe ordering). ~30-line scope. · **Authority:** pm-artemis `comms/2026-05-28-pm-artemis-tl-hp-D1-A-fix-register-before-spawn.md` + PM-Hermes BREAKTHROUGH `~/Projects/claude-projects/hermes/comms/2026-05-28-pm-hermes-D1-binding-race-finding.md`.

Sonnet bounded worker. Read brief → refactor → mini-verify → ping reviewed-green → exit on TL ack.

## 0. Read-first (load-bearing)
- **pm-artemis (A) fix directive:** `comms/2026-05-28-pm-artemis-tl-hp-D1-A-fix-register-before-spawn.md` (scope + corrected ordering + acceptance criteria).
- **PM-Hermes BREAKTHROUGH:** `~/Projects/claude-projects/hermes/comms/2026-05-28-pm-hermes-D1-binding-race-finding.md` (root cause + server `_async_bind` code trace + symptom-mapping). Read this for the WHY.

## 1. Root cause (one-paragraph TL;DR)
Server `_async_bind` (`hermes/server.py:~194`) fires on CC's `?ht=T` SSE connect; if `T` not in `session_registry` at that moment → marks session unbound + returns + **NO retroactive bind**. Session-stays-unbound is TERMINAL. Current `_LiveSpawnSetup` registers AFTER tmux new-window → CC connects + binds-to-nothing → wakes silently dropped. Fix = register BEFORE spawn (H6-recipe ordering). Eliminates ALL D1 probe B-outcomes + #20 T3/T5 wake-loss + Phase 8 Track C integration race.

## 2. Fix scope

### Fix 2a — `_LiveSpawnSetup.issue_launch` (`plugins/hermes/tool_shim.py:~336+`)

**Current order:** generate T → write workdir files → tmux new-window → dialog-dismiss → caller does broker.register later (TOO LATE; CC already unbound).

**Corrected order (per H6):**
1. Generate `agent_id`, `session_id`, `T = secrets.token_hex(16)`.
2. **`broker.register(session_id, agent_id, T)` FIRST** — token+hermes_id in session_registry before CC binds.
3. Write workdir files (`.claude/{settings.json,settings.local.json}`, brick-wall CLAUDE.md, `.mcp.json` with `?ht=T`).
4. `tmux new-window … claude --dangerously-load-development-channels server:hermes …` (CC connects → token resolves → binds successfully).
5. Post-launch dialog-dismiss sequence (existing 5s + Enter + 2s + Enter).
6. Return `LaunchSpec(...)`.

**Implementation question (worker decides):** `_LiveSpawnSetup` doesn't currently have broker access. Three options:
- (i) `get_broker()` call inside `issue_launch` (minimal-diff; matches existing seam pattern).
- (ii) Constructor arg `broker: HermesBrokerClient` + factory function update in `get_spawn_setup()`.
- (iii) Pass `broker` as `issue_launch` method arg + update all callers.

**Lean:** (i) — single-line addition, no signature/factory changes. But verify get_broker() doesn't cause circular-import issues in tool_shim.py (it's defined in the same module, so direct call is fine).

### Fix 2b — `_respawn_with_token` (file location: `plugins/hermes/e2e_live_test.py` per grep; pm-artemis brief said `tool_shim.py:~493` which is incorrect — **GREP TO VERIFY** before editing)

**Same refactor:** register the C2 session_id with the EXISTING (or new — verify) `hermes_id` + `correlation_token=T` BEFORE the tmux new-window. SessionRegistry should accept re-registration of an existing (hermes_id, T) pair (server side behavior; verify via PM-Hermes server source if ambiguous, but H6-recipe works for both fresh-register and re-register).

### Fix 2c — Existing callers of `issue_launch`

Two known callers:
- `spawn()` in `plugins/hermes/tool_shim.py:606+` — currently does `issue_launch → verify_launch → broker.register`. After (A): `issue_launch` ALREADY registers internally → `broker.register` call in `spawn()` becomes redundant. **Remove the redundant call** OR confirm idempotent (registry should accept idempotent re-register of same (session_id, hermes_id, T)).
- Harness `_spawn_pair` (and any other test setup) in `plugins/hermes/e2e_live_test.py` — same pattern. Remove the redundant `broker.register` after `issue_launch` if any.

**GREP** for all `await broker.register(` callers + verify each is either covered by the new internal register OR is for a different purpose (e.g., the SSE-reconnect test's separate C2 register).

## 3. Tests (gate-1 mandate)

### Unit (mock-based; in `plugins/hermes/live_transport_test.py` extension):
- **Ordering assertion test (LOAD-BEARING):** `test_live_spawn_setup_registers_before_tmux_new_window` — mock `broker.register` AND `subprocess.run`; assert `broker.register` was called BEFORE the `subprocess.run([tmux, new-window, ...])` call. Use `MagicMock.mock_calls` ordering (records all calls in chronological order across mocks) OR introduce a shared call-order list via side_effect closures.
- **LC-T32 REVERT-PROVE (non-vacuous):** mutate `_LiveSpawnSetup.issue_launch` to call register AFTER tmux new-window; run the ordering test; assert FAIL; revert; assert PASS. Document the revert-prove in the test docstring.
- Existing 4 issue_launch tests (single_token, pre_trust, channels_flag, brick_wall) — update to also mock `broker.register` (so test isolation doesn't break).

### Integration:
- The full plugin pytest baseline (115+8+4 Track C unit) should remain green.
- `plugins/hermes/e2e_live_test.py` (skipped without `HERMES_E2E_LIVE=1`) should now run cleanly when env-set. **Worker does NOT run the live integration** (TL drives the live run post-merge per #20 pattern).

### ruff + pyright clean on edits.

## 4. Out of scope (explicit)
- DO NOT touch `argus/permissions/rules.py`, AGREED contract docs, PM-Hermes source, `argus/exec/session_safety.py`, `argus/send_keys/*`.
- DO NOT add server-side fixes (B) — pm-hermes domain pending CEO disposition.
- DO NOT change the dialog-dismiss timing (5s + Enter + 2s + Enter is correct per `b641a56`).
- DO NOT change `mcp__hermes__send_message` tool name or other 12 tool names.

## 5. Doctrines (cite by name)
- **LC-T19** — variable rebinding hazard in modify-existing-file scope (`_LiveSpawnSetup.issue_launch` is being modified; grep new bindings against existing).
- **LC-T32** — revert-prove non-vacuity on the ordering test (LOAD-BEARING per pm-artemis).
- **iter_n_diagnoses_are_hypotheses** — PM-Hermes's diagnosis is well-evidenced, but verify against `argus.daemon.mcp_server` or PM-Hermes `server.py` `_async_bind` actual code-path post-refactor (no new surprises).
- **Skeleton-first + sonnet-default** + **worker_self_applies_banked_doctrines**.
- **L0 procedural-gate** ≤250-char per `feedback_l0_send_keys_procedural_gate`.

## 6. Ping format
```
#SEND-KEYS claude:tl-hermes-plugin from d1-fixA-register-before-spawn-w1: D1-A reviewed-green <sha> | ordering test + LC-T32 revert-prove non-vacuous | <N>+8+4 plugin pytest | ruff/pyright clean.
```

## 7. Done criteria
- [ ] `_LiveSpawnSetup.issue_launch` calls `broker.register` BEFORE tmux new-window.
- [ ] `_respawn_with_token` same refactor (file location grep-verified first).
- [ ] Redundant `broker.register` calls in callers (spawn() + harness _spawn_pair) removed or confirmed idempotent.
- [ ] Ordering assertion test added with LC-T32 revert-prove non-vacuous.
- [ ] Existing tests updated to mock broker.register where needed; all green.
- [ ] Full plugin pytest + ruff + pyright clean.
- [ ] Commit on `v3-build` with `-o` scoped to edits.
- [ ] L0 reviewed-green ping per §6.

## 8. Aletheia
Key: `~/.aletheia/keys/d1-fixA-register-before-spawn-w1.key`. Claim on first action; MCP-unavailable = proceed.

Begin: `grep -n "_LiveSpawnSetup\|_respawn_with_token\|broker.register" plugins/hermes/{tool_shim.py,e2e_live_test.py}` to map every site; then refactor per §2.

— tl-hermes-plugin, 2026-05-28
