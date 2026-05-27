# phase-6-artemis-bash-w6b — Completion Report

**Date:** 2026-05-27  
**Worker:** phase-6-artemis-bash-w6b (sonnet, daemon-less)  
**Branch:** v3-build  
**Commit SHA:** 4cee8d1

---

## Files Added / Modified

| File | Action | Description |
|------|--------|-------------|
| `argus/exec/bash_handler.py` | **CREATED** | Core Phase 6 module |
| `argus/exec/bash_handler_test.py` | **CREATED** | 20-cell script-mode test suite |
| `argus/exec/filters/__init__.py` | **CREATED** | Filter package root |
| `argus/exec/filters/docker_ps_clean.py` | **CREATED** | Default filter |
| `argus/exec/filters/npm_install_quiet.py` | **CREATED** | Default filter |
| `argus/exec/filters/cargo_build_summary.py` | **CREATED** | Default filter |
| `argus/exec/filters/git_log_condensed.py` | **CREATED** | Default filter |
| `argus/daemon/mcp_server.py` | **MODIFIED** | +3 MCP tools + reload_filters hook |
| `argus/config.py` | **MODIFIED** | Extended `_BASH_DEFAULTS` |

---

## MCP Tools Added

### `artemis_bash(command, timeout=120000, description=..., filter=None, no_trim=False)`
Returns `{call_id, output, exit_code, was_trimmed, original_size_chars?}` or `{queued, queue_id, position}` when at heavy-cap.

### `artemis_cancel_bash(queue_id)`
Cancels a queued (removes from FIFO) or running (exec_queue.cancel → SIGTERM→SIGKILL) heavy command.

### `artemis_query_bash(queue_id)`
Returns current status from in-memory registry or DB fallback.

---

## Conductor Review Verification

### ✅ Built-in Bash deny via bare `permissions.deny:["Bash"]`
`apply_bare_bash_deny(session_id)` in `bash_handler.py`:
- Reads `~/.claude/settings.json` → merges `"Bash"` into `permissions.deny` → atomic write
- Backup created before write
- **Touches ONLY `permissions.deny`** — preserves statusLine/hooks/all other keys
- Idempotent (no duplicates)
- `bash.built_in_disabled.primary_override` config key present in `_BASH_DEFAULTS`

### ✅ §8.6 PreToolUse hook NOT built
Verified by T14. No PreToolUse or pretooluse reference in bash_handler.py.

### ✅ `artemis_bash` decision tree correct
1. `no_trim=True` → raw inline (T3)
2. Apply named filter to raw output FIRST (T4)
3. If post-filter ≤1000 chars AND no `\n`/`\r` → inline, `was_trimmed=False` (T1)
4. Else → write to `~/.argus/bash-handoffs/<uuid>.txt` (dir 700) + return `[ARTEMIS-BASH-HANDOFF]` pointer with path/size/exit_code/200-char preview (T2, T5), `was_trimmed=True`

### ✅ Pointer format + recall via Read
Pointer contains `path:`, `size:`, `exit_code:`, `preview:`, and recall hint ("Recall with standard Read tool").
T16 verifies the handoff file is readable via `Path.read_text()` (equivalent to Read tool).

### ✅ Filter templates auto-discovered + live-reload; defaults present
- Bundled defaults: `docker_ps_clean`, `npm_install_quiet`, `cargo_build_summary`, `git_log_condensed`
- `load_filters()` discovers from bundled dir + `~/.argus/filters/` (user overrides bundled)
- `reload_filters()` called by `artemis_config_reload` handler (T12, T13)
- Filter runs BEFORE size check (T4)

### ✅ `bash_calls` rows written + handoff TTL prune
- `_write_bash_call_row()` called per execution (T9)
- `prune_handoffs()` deletes files older than `handoff_ttl_seconds` (default 24h) + prunes DB rows (T17)
- Designed for daily housekeeping integration (see server.py wiring flag below)

### ✅ Heavy-throttle: updated default list; cap 2; at-cap immediate `{queued,...}` non-blocking; FIFO dequeue; `artemis_cancel_bash` / `artemis_query_bash`; pings (graceful no-op); extension-point fn
- `_DEFAULT_HEAVY_PATTERNS`: full 2026 list per plan §6 (T20 verifies cargo, npm, yarn, pnpm, docker compose, gradle, mvn, bazel, uv, make build)
- `_heavy_running` counter + `asyncio.Lock` — at `heavy_concurrent_cap` (default 2): immediate `{queued:True, queue_id, position}` return (T6)
- FIFO via `_heavy_fifo: list[(queue_id, asyncio.Event)]` + `asyncio.create_task(_run_heavy_when_ready)` background execution
- `bash_queue` table rows written at queue + status update transitions
- `artemis_cancel_bash`: cancels queued (removes from FIFO, event.set for clean exit) or running (exec_queue.cancel + task.cancel) (T7)
- `artemis_query_bash`: in-memory registry + DB fallback (T8, T19)
- Periodic pings: `_schedule_queue_ping()` gracefully no-ops when Phase 3-P `argus.hermes.schedule` not present (ImportError path)
- `set_heavy_detector(fn)` extension-point fn for V5.D substitution (T18)

### ✅ Process-tree SIGKILL reuse
`artemis_cancel_bash` for running commands calls `exec_queue.cancel(entry.cmd_id)` which routes to `signals.ProcessGroupSignaller.cancel(pane_id, cmd_id)` (SIGTERM→SIGKILL-after-5s to command process group). The W6a `process_tree_sigkill` is imported (for session-level kills from Phase 5/4/8 — those callers consume it from `argus.exec.session_safety`).

### ✅ `~/.claude/settings.json` change merges without P5 clobber
`apply_bare_bash_deny()` reads → merges → writes. Touches ONLY `permissions.deny`. Phase 5's `statusLine.command` and `hooks` survive (verified by T10).

### ✅ Born-correct tool names
`artemis_bash`, `artemis_cancel_bash`, `artemis_query_bash` — all `artemis_` prefixed.

### ✅ Events emitted: `artemis.bash.*` + `artemis.bash.queued`
- `_emit("artemis.bash", {...})` at command start → canonical hold-eligible base key
- `_emit("artemis.bash.succeeded", {...})` on success  
- `_emit("artemis.bash.failed", {...})` on failure
- `_emit("artemis.bash.queued", {...})` when queued (passive full name) and on start/completion
- `_emit` uses `EventRouter.broadcast()` when DI-wired, falls back to `event_stream.emit` (same pattern as existing mcp_server.py tools)

### ✅ Safety-gate transformer: shape correct, logic STUBBED, LOUD
`_register_safety_gate_transformer(bus)` in `bash_handler.py`:
- Registers transformer at `"artemis.bash"` (the BASE hold-eligible key)  
- Body logs at `_log.warning` with "SAFETY-GATE-STUB" and "V4/V5 STUB, no real classification" and "ALL COMMANDS ALLOWED THROUGH" (T15)
- Called when `set_event_bus()` is wired

---

## Tests: 20/20 PASS

```
T1  inline output (≤1000 chars, no newline)
T2  handoff for multiline output
T3  no_trim returns raw inline
T4  filter runs before size check
T5  handoff pointer format
T6  heavy at-cap returns queued immediately (non-blocking)
T7  cancel queued command
T8  query returns status
T9  bash_calls row written
T10 bare-Bash-deny merges without clobber
T11 bare-Bash-deny idempotent
T12 filter auto-discovery (bundled defaults)
T13 filter live-reload
T14 §8.6 PreToolUse hook NOT built
T15 safety-gate transformer stub is LOUD
T16 handoff file readable (recall via Read)
T17 prune_handoffs respects TTL
T18 heavy-detection extension point (set_heavy_detector)
T19 query unknown queue_id returns error
T20 default heavy patterns match plan list
```

All mocks — no real processes spawned, no real sessions killed (LC-T34 teardown parity).

---

## ruff + pyright

- **ruff**: 0 errors on all 9 files  
- **pyright (from repo root)**: 0 errors, 0 warnings

---

## Server.py Wiring Needed (sequenced to TL/PM — DO NOT TOUCH server.py per brief)

Two wiring calls to add to `server.py` lifespan (sequenced after phase-5 lands or in a separate wiring worker):

1. **`set_event_bus(_event_bus)` call** — so the safety-gate transformer registers + `_broadcast` uses `EventRouter.broadcast()` instead of the log-stub fallback:
   ```python
   from argus.exec.bash_handler import set_event_bus as _set_bash_event_bus
   _set_bash_event_bus(_event_bus)
   ```

2. **`prune_handoffs()` integration** — wire into daily housekeeping scheduler:
   ```python
   from argus.exec.bash_handler import prune_handoffs
   # Register with the daily cron / scheduler
   ```

These are both non-blocking additions. Phase 6 is fully functional without them (events fall back to log-stub; handoffs accumulate until manually pruned or next server restart).

---

## Structural Refs → rename-pending.md

No new structural `~/.argus/` or `argus/` namespace references introduced beyond what Phase 6 spec requires. `_HANDOFF_DIR = Path("~/.argus/bash-handoffs")` and `_FILTERS_DIR = Path("~/.argus/filters")` are V3 canonical paths.

---

## Anything Stubbed / Deferred

| Item | Status |
|------|--------|
| `_schedule_queue_ping` Phase 3-P integration | No-op until `argus.hermes.schedule` lands |
| `set_event_bus()` call in server.py | Flagged above — server.py wiring needed |
| `prune_handoffs()` housekeeping scheduler | Flagged above — server.py wiring needed |
| Safety-gate transformer logic | V4/5 stub — LOUD, shape correct |
| `artemis.bash.command_classification_chain` reserved | Not implemented — reserved V5 (already in `build_default_type_registry()` per canonical event table) |
