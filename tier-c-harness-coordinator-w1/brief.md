# Worker Brief — Tier C Harness §2.1.2 Coordinator (W1)

**Worker ID:** `tier-c-harness-coordinator-w1`
**Class:** Implementation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 30–45min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.2 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Wave:** 2 (depends on §2.1.1 spawn-primitive LANDED)
**Reference dependency:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` (authored by §2.1.1 worker; consume its stdout JSON contract)

---

## §0 — Scope

Author `livetest-multi-coordinator.py` — Python orchestration helper that test-CEO invokes to fan-out spawn of N children via the §2.1.1 primitive, collect status, verify hierarchy, and provide teardown.

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py` (executable; mode 0755; shebang `#!/usr/bin/env python3`)

## §1 — Pre-flight: verify §2.1.1 contract

Before authoring, verify §2.1.1 has landed + read its actual stdout contract:

```bash
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && \
echo "PRE-FLIGHT OK"
```

Then `grep -n "json" /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` to confirm stdout JSON shape matches DRAFT-1 §2.1.1.

**Expected stdout JSON (consume verbatim — LC-T16 full-consumption):**
```json
{"name":"<name>","agent_id":"<name>","window":"livetest:<name>","tmux_target":"livetest:<name>","pid":<pid>,"parent_id":"<parent or null>"}
```

**If §2.1.1 shape diverges from this:** REPORT to pm-argus via STATUS_REPORT immediately + halt. Do NOT silently adapt — fold-pre the brief if needed.

## §2 — Functional requirements

1. **`spawn_children(specs: list[dict]) -> dict[str, dict]`** function:
   - Input: list of dicts each shaped `{"role": "...", "name": "...", "parent_id": "..."|None, "scope": "..."|None}`
   - For each spec, invoke `livetest-multi-spawn.sh` via `subprocess.run` with appropriate flags
   - Use `concurrent.futures.ThreadPoolExecutor` (max_workers=10) for parallel fan-out
   - Capture each subprocess RC + stdout (parse JSON per §1) + stderr
   - Return dict mapping `name` → `{pid, agent_id, window, tmux_target, registration_ts, scope, parent_id, status}`
   - `registration_ts` = wall-clock ts when subprocess completed (UTC ISO 8601)
   - `status` = "ACTIVE" if subprocess RC=0 AND child appears in `orchestrator-ctl agent-list` post-spawn; "FAILED" otherwise

2. **`wait_for_active(names: list[str], timeout_s: int = 60) -> dict[str, str]`** function:
   - Polls `orchestrator-ctl --endpoint $LIVETEST_ADMIN_ENDPOINT agent-list` every 2s
   - Returns dict mapping `name` → `"ACTIVE"|"DEAD"|"TIMEOUT"`
   - Timeout default 60s (per DRAFT-1 §2.1.2)

3. **`teardown(names: list[str]) -> dict[str, dict]`** function:
   - For each name:
     - `orchestrator-ctl --endpoint $LIVETEST_ADMIN_ENDPOINT agent-status <name> DEAD` (idempotent mark-dead)
     - `tmux kill-window -t livetest:<name>` (idempotent; ignore if window already gone)
     - Remove Aletheia keyfile at `~/.aletheia-livetest/keys/<name>.key` (only if path matches expected prefix — refuse if outside `~/.aletheia-livetest/keys/`)
     - Remove sidecar IPC dir under `$LIVETEST_DIR/run/orchestrator-livetest/sidecars/<name>/` if exists
   - Return dict mapping `name` → `{daemon_marked, tmux_killed, keyfile_removed, sidecar_cleaned}` per step
   - **Sealed mandate:** teardown MUST NEVER touch keyfiles outside `~/.aletheia-livetest/keys/` (prod keys live at `~/.aletheia/keys/`).

4. **CLI entry point** (for direct invocation; coordinator pattern):
   - `python3 livetest-multi-coordinator.py spawn --specs-json /path/to/specs.json`
   - `python3 livetest-multi-coordinator.py teardown --names "name1,name2,name3"`
   - `python3 livetest-multi-coordinator.py status --names "name1,name2,name3"`
   - Emits JSON to stdout per subcommand; structured logging to stderr.

5. **Module-level `_log` logger** per banked `feedback_argus_module_logger_naming_convention` (underscore-prefix `_log = logging.getLogger(__name__)`).

6. **Safety guards** (refuse to run if):
   - `LIVETEST_DIR` unset or doesn't point to argus-v2-livetest path
   - `LIVETEST_ADMIN_ENDPOINT` doesn't contain `argus-v2-livetest`
   - §2.1.1 spawn script not executable at expected path
   - Any spec's `name` matches regex `[^a-z0-9-]` (reject; per banked agent_id regex)

## §3 — Counter-tests (document; do NOT execute live daemon)

Document in `<workdir>/TEST-EXERCISES.md`:

1. **Happy path:** `spawn_children([{"role": "test-pm", "name": "pm-a", "parent_id": "test-ceo"}, {"role": "test-pm", "name": "pm-b", "parent_id": "test-ceo"}])` → both ACTIVE; both windows visible via `tmux list-windows -t livetest`
2. **Counter-test (bad parent):** spec with `parent_id="nonexistent"` → child subprocess fails; `status="FAILED"`; coordinator does NOT clean up siblings (they remain ACTIVE)
3. **Counter-test (collision):** two specs with same `name` → coordinator detects pre-spawn via dedup-on-input (raise ValueError) OR second subprocess rejects (status="FAILED")
4. **Counter-test (timeout):** spawn child + immediately call `wait_for_active(["nonexistent-name"], timeout_s=5)` → returns `{"nonexistent-name": "TIMEOUT"}` cleanly
5. **Counter-test (teardown safety):** call `teardown(["pm-a"])` after pm-a already dead → idempotent (all keys still report `False` or `"already_gone"`; no exception)

## §4 — Disciplines (carry from Tier B + V2)

- **LC-T1:** absolute paths everywhere; never use relative `cd` or `os.path.join` with relative segments.
- **LC-T4:** verify imports + symbols (`subprocess`, `concurrent.futures.ThreadPoolExecutor`, `json`, `argparse`) — stdlib only; no third-party.
- **LC-T5:** N/A (no SQL schema).
- **LC-T16:** full-consumption of §2.1.1 stdout JSON — if §2.1.1 shape diverges from §1's expected, halt + report; do NOT silently adapt.
- **LC-T18:** Hermes-Argus boundary — coordinator uses orchestrator-ctl (Hermes-admin); does NOT touch Argus surface.
- **LC-T19:** variable rebinding hazard — module-level `_log` underscore-prefix per banked convention.
- **A5 SEALED:** NEVER log Aletheia keyfile bytes/hex/token-bytes; coordinator's logging MUST scrub any subprocess output that might contain them.
- **Strategy 1 dual-prong:** no pytest; document operator test procedures only (TEST-EXERCISES.md).
- **LC-PR-A counter-test revert-prove:** the §3 counter-tests REVERT-PROVE happy-path correctness.

## §5 — Pre-flight (step 1a, before any tool use)

```bash
# Verify §2.1.1 has landed + python3 + reference template available
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && \
test -f /home/claude/Projects/argus-v2-livetest/env.sh && \
command -v python3 >/dev/null && \
echo "PRE-FLIGHT OK"
```

If pre-flight fails (especially §2.1.1 not landed yet): STATUS_REPORT to pm-argus immediately + halt; do NOT proceed without the spawn-primitive contract verified.

## §6 — §13 surface

When coordinator authored + TEST-EXERCISES.md complete:
- **Primary:** `mcp__hermes__send_message(target="pm-argus", message_type="STATUS_REPORT", payload="...")` with 1-line summary + file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.2 coordinator LANDED; Read /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py + /home/claude/Projects/kyle-projects/argus/tier-c-harness-coordinator-w1/TEST-EXERCISES.md`

After STATUS_REPORT trace_id confirmed, `exit` clean.

## §7 — Out of scope

- Do NOT author §2.1.1 (already landed by W1) — REFERENCE only.
- Do NOT author chaos toolkit, smoke-verify, cross-PM probe, or docs (other waves).
- Do NOT execute against live daemon (Strategy 1; no fixture-runs).
- Do NOT modify §2.1.1 spawn primitive even if shape diverges — REPORT to pm-argus and halt.
- Do NOT spawn child agents.

## §8 — Commit discipline

`git commit -o <paths>` (path-restricted). Repo: `/home/claude/Projects/argus-v2-livetest/`. Commit message: `feat(tier-c/harness/w1): livetest-multi-coordinator.py — multi-session orchestrator (§2.1.2 PR-A)`
