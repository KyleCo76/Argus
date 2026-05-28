# BRIEF — phase9-lethe-w1 (sonnet, one-shot, bounded) — Wave-4 Item 1

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Parent:** `tl-hermes-plugin` (L0 to `claude:tl-hermes-plugin` only). · **Scope:** Phase 9 — Lethe ctx-monitor plugin (ALERT-ONLY migration); + folded #67 doc-rename hygiene. · **Authority:** pm-artemis Wave-4 brief Item 1 (`comms/2026-05-28-pm-artemis-tl-hp-wave4-brief.md`).

Sonnet one-shot bounded worker. Read brief → build → three-review → exit on TL ack. Comms = L0 file-pointer to `claude:tl-hermes-plugin`. V2 Hermes daemon retired (no `mcp__hermes__*`); Aletheia available.

## 0. Read-first (load-bearing)

| Doc | Path | Why |
|---|---|---|
| **Pm-artemis Wave-4 brief** | `comms/2026-05-28-pm-artemis-tl-hp-wave4-brief.md` | Item 1 has the spec (scope, V5 fence, plugin autonomy, config root, opt-out, reload, retire ctx-monitor.sh). |
| **Plan L961-1003** | `~/Projects/ideas/kyle/argus-v3/<the plan>` | Phase 9 detailed scope. |
| **Verification L1015-1020** | (same plan) | Acceptance criteria + the **negative test L1019** (no auto-`/compact`, no tool-call interception — V5 fence). |
| **Plugin exemplar** | `plugins/hermes/argus-plugin.toml` + `plugins/hermes/__init__.py` + `plugins/hermes/manifest.py` (if exists) + the supervisor that loads it | Born-correct structure for `plugins/lethe/`. |
| **Emit site** | `argus/budget/ladder.py:175` | `argus.session.ctx_changed` (LOAD-BEARING; you subscribe). Verified by TL pre-flight. |
| **Internal send** | `plugins/hermes/internal_send.py:24` | `artemis_hermes_send_internal` — your alert emit path. Verified importable. |

## 1. Build deliverables

Create `plugins/lethe/` mirroring `plugins/hermes/`:
- `argus-plugin.toml` — Pydantic-Discriminator manifest declaring `Events` capability subscribing to `argus.session.ctx_changed` in **Listener** mode. Born-correct tool name: `artemis_lethe_disable` (opt-out per #session). Subscribe also to `artemis_config_reload` for live reload.
- `__init__.py` — exports.
- `plugin.py` (or equivalent per exemplar) — lifecycle hooks (init/start/stop). Loaded by existing supervisor on daemon start.
- `compaction_ladder.py` (or similar) — config parser + threshold comparator + alert dispatcher.
- Co-located test suite (`*_test.py` per project convention).

**Behavior (Listener):** on `argus.session.ctx_changed` (payload = `{five_hour_pct, seven_day_pct, recorded_at}` per emit site at `argus/budget/ladder.py:170-175`):
1. Read own configs: `~/.argus/plugins/lethe/compaction-ladder.yaml` (default) + optional `~/.argus/plugins/lethe/sessions/<friendly-name>/compaction-ladder.yaml` (per-session override, merged).
2. Compare new pct vs ladder thresholds (defaults `50/70/80/90/95`).
3. On threshold CROSSING (new pct ≥ threshold AND prior pct < threshold), send Hermes alert via `artemis_hermes_send_internal(...)`. Throttle: one alert per session per threshold per session-lifetime (use in-memory state + persist last-seen-thresholds via a small JSON state file `~/.argus/plugins/lethe/state.json` so restart doesn't re-fire all alerts).
4. **Listener mode** — no return value to event bus; pure side-effect.

**Plugin autonomy mandate:**
- Argus core does NOT parse Lethe's configs. Lethe owns file layout, formats, validation, error handling.
- Bad config → emit `RejectError`-shaped informational log (NOT raise to event bus) + fall back to last-known-good (in-memory) OR defaults if no prior good config. **Daemon must NOT crash on bad Lethe config** (this is a critical robustness invariant).
- Live reload: subscribe `artemis_config_reload` → re-read configs without restart.

**Config root:** `~/.argus/plugins/lethe/` (Phase 10 atomic flip later — DO NOT write `~/.artemis/` paths yet).

**Coverage:** all Argus-managed sessions monitored by default; opt-out via `artemis_lethe_disable #session` tool OR per-session config flag.

**Retire `ctx-monitor.sh`** (Lethe replaces it). If ctx-monitor.sh is currently invoked by some launcher/cron/script, locate + remove invocations + remove the script file. Document the retirement.

## 2. #67 doc-rename hygiene (folded into this scope per CEO)

- `argus/budget/ladder.py:169` — comment `(LOAD-BEARING — Lethe/P9 listens)` → reword to V3-scope wording, e.g. `(LOAD-BEARING — ctx-monitor plugin listens)`. Your call on exact phrasing; goal = V3-scope clarity (V3 is alert-only, not V5 evolved-Lethe).
- `pm-instructions.md:44` — `"Argus-Hermes plugin, Lethe, ..."` → reword to `"Argus-Hermes plugin, ctx-monitor, ..."`.
- **Plugin directory stays `plugins/lethe/`** (structural per plan L979); ONLY user-facing wording changes to "ctx-monitor".

## 3. Out of scope (V5 fence — LOAD-BEARING NEGATIVE TEST L1019)

**DO NOT** implement:
- Auto-`/compact` triggering (V5.L).
- Own-compaction method (V5.L).
- Tool-call interception (V5.L).

**Negative test mandate:** add explicit test asserting NO auto-`/compact` is fired by Lethe + NO tool-call interception hook is registered. This is the V5-fence proof — the test mutation-fails if you accidentally implement V5.L scope.

## 4. Tests required

- Unit: config parse (good + bad), threshold-crossing detection (rising-edge only), alert dispatch via `artemis_hermes_send_internal` (mock the import; assert called with correct args), opt-out (tool + flag), live reload, last-known-good fallback on bad config, state-file persist of last-seen-thresholds.
- **Negative test L1019:** assert Lethe registers NO hook for tool-call-interception + Lethe never calls anything that triggers `/compact`.
- Full plugin pytest must stay green (existing 77+ pass + your new Lethe tests).
- ruff + pyright clean on `plugins/lethe/` (use `ruff` / `pyright` from PATH; banked `argus_venv_tooling_path_resolution`).

## 5. Doctrines (cite by name; trust self-application)

- **LC-T5/T16** — grep-verify symbol + full consumer semantics BEFORE writing code that consumes them.
- **LC-T19** — variable rebinding hazard in modify-existing-file scope (you ARE modifying `argus/budget/ladder.py` comment + `pm-instructions.md`).
- **Skeleton-first + sonnet-default** — fast iteration; reuse `plugins/hermes/` patterns verbatim where applicable.
- **Born-correct naming** — `artemis_lethe_disable` (tool), `argus.session.ctx_changed` (event you subscribe to). Structural namespace stays `argus`/`~/.argus/` (NOT `~/.artemis/`) until Phase 10.
- **Never silently fail** — every rejection → `RejectError {reason, human_message, correction_hint}` (informational log, not raise).
- **Pre-compact discipline** — ctx >70% → write state-doc to `comms/2026-05-28-phase9-lethe-w1-state-doc.md` BEFORE asking TL to compact.

## 6. Three-review gate

1. **Self-review** — tests green; ruff/pyright clean; negative test L1019 confirmed; bad-config doesn't crash daemon (verify); doc-rename touches landed.
2. **TL-verify** (me) — re-run + independent revert-prove on negative test (mutation should fail it).
3. **PM commissioned review** (gate-2) + consolidation (gate-3) — my forward when gate-1 green.

## 7. Ping format (L0 ≤250 chars + procedural gate per `feedback_l0_send_keys_procedural_gate`)

```
#SEND-KEYS claude:tl-hermes-plugin from phase9-lethe-w1: LETHE reviewed-green <sha> | tests N/N | ruff/pyright clean | negative-test-L1019 confirmed | ctx-monitor.sh retired.
```

## 8. Done criteria

- [ ] `plugins/lethe/` created; loads + subscribes to `argus.session.ctx_changed` + `artemis_config_reload`.
- [ ] Threshold crossing → alert via `artemis_hermes_send_internal` (rising-edge only, throttled).
- [ ] Per-session config override + opt-out (`artemis_lethe_disable` tool + flag) work.
- [ ] Bad config → informational log + fallback; daemon doesn't crash.
- [ ] **Negative test L1019** passes (no auto-`/compact`; no tool-call interception).
- [ ] `ctx-monitor.sh` retired (script removed + invocations removed).
- [ ] #67 doc-rename touches: `argus/budget/ladder.py:169` comment + `pm-instructions.md:44`.
- [ ] Full plugin pytest + ruff + pyright clean.
- [ ] Commit on `v3-build` with `-o` scoped to your edits.
- [ ] L0 reviewed-green ping per §7.

## 9. Aletheia
Key: `~/.aletheia/keys/phase9-lethe-w1.key`. Claim on first action (`mcp__aletheia__claim(key=<contents>)`; MCP-unavailable = proceed). Read-only on the source plan + the brief + the hermes plugin exemplar. EDIT only files under `plugins/lethe/` + the specific #67 doc-rename targets.

Begin now. Read pm-artemis brief Item 1 first, then plan L961-1003 + verification L1015-1020, then build.

— tl-hermes-plugin, 2026-05-28
