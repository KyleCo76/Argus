# Tier D W2 Sidecar-Kill Investigation — Pre-Compact State Doc

**Worker:** tier-d-w2-sidecar-kill-investigation
**Date:** 2026-05-23 ~17:57Z CDT
**Context at write:** ~72%
**Parent:** pm-argus

---

## §1 — Investigation Status

**Phase:** Investigation COMPLETE; final verification run in progress (pending one more tier-c-32 run to confirm PASS or identify residual fix needed).

---

## §2 — Root Cause Findings

### §2.1 — Primary root cause (CONFIRMED via experimentation)

**H3 + H4 = WRONG.** The pgrep pattern in `chaos-inject.sh` is CORRECT and WORKS.

**H1 VARIANT = ROOT CAUSE:** The sidecar process is NOT running when chaos-inject tries to kill it — confirmed from:
1. `livetest-sidecar-test-32.log` shows "1 MCP server failed · /mcp" in Claude TUI
2. Direct test: pgrep finds sidecar when it's actually running → kill_rc=0 ✓
3. Token persistence: `state.db` has NO token tables → tokens are in-memory only

### §2.2 — Why sidecar isn't running (two contributing factors)

**Factor A — Daemon restart loses tokens (iter-5 root cause):**
- Run order: 06→08→31→32 (daemon-kill scenarios run BEFORE sidecar-kill)
- In iter-5 (no supervisor): daemon killed 3 times before 32 ran → daemon DEAD
- When 32 tried to spawn: daemon DEAD → registration token lost → sidecar REGISTER rejected → sidecar exits
- pgrep finds nothing → kill_rc=1

**Factor B — Spawn rc=2 window collision (STILL PRESENT):**
- When previous run of tier-c-32 fails, teardown cleans up the window
- BUT: coordinator spawn script exits with rc=2 on window collision
- Coordinator STILL returns SPAWN_RC=0 (coordinator exits 0 even on spawn failure)
- tier-c-32 script only checks `$SPAWN_RC` not spawn output content
- If window exists from prior run → spawn fails silently → no new sidecar → kill_rc=1

### §2.3 — W1 supervisor status

Supervisor IS deployed and active:
```
systemctl --user status orchestrator-livetest → active (running) since 17:34:04
```
Restart counter=5 (has restarted multiple times already).

With W1 supervisor: daemon auto-restarts after 06/08/31 chaos. When 32 runs:
- Daemon is alive (supervisor ensures this)
- Fresh token minted in CURRENT daemon instance
- Sidecar registers successfully against SAME instance
- **Factor A should be FIXED by W1**

**But Factor B remains: spawn window collision still causes silent failure.**

---

## §3 — Fix Needed

### Primary fix: tier-c-32 script — check spawn actually succeeded

The scenario script must validate that spawn produced a RUNNING agent before attempting kill.

**Current bug in tier-c-32 (line 15-21):**
```bash
SPAWN_OUT=$(timeout 90s python3 coordinator.py spawn ...) ; SPAWN_RC=$?
if [ $SPAWN_RC -ne 0 ]; then
  VERDICT="SKIP"
else
  sleep 15
  KILL_OUT=$(chaos-inject.sh sidecar-sigkill ...) ; KILL_RC=$?
```

`$SPAWN_RC` is coordinator's exit code (always 0). Spawn status is in `$SPAWN_OUT` JSON.

**Fix:** Parse SPAWN_OUT to check agent status. If status=FAILED (spawn rc=2 window collision or other failure), skip. Alternatively: verify sidecar actually running via pgrep before kill attempt.

### Secondary fix: improve teardown robustness or clean state between runs

Window collision (rc=2) can occur if prior run's tmux window wasn't cleaned. But the main fix is in the scenario script validation.

---

## §4 — Evidence Summary

| Test | Result | Notes |
|------|--------|-------|
| pgrep pattern test (against running sidecar) | MATCH ✓ | Pattern is correct |
| chaos-inject against running sidecar | kill_rc=0 ✓ | Kill mechanism works |
| background spawn + chaos-inject | PASS ✓ | End-to-end works when daemon alive |
| tier-c-32 direct run | FAIL (kill_rc=1) | Spawn likely failed silently |
| Sidecar with bogus token | Exits after ~10s | Token rejection causes sidecar exit |
| token persistence | In-memory only | Daemon restart loses tokens |
| Run order in iter-5 | 06→08→31→32 | Daemon killed before 32 every time |

---

## §5 — Next Steps After Compact

1. **Fix tier-c-32 script:** Add spawn-success validation before kill attempt. Check SPAWN_OUT JSON for status=FAILED; if so, emit "SKIP" with reason.

   File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh`
   
   Fix location: After `SPAWN_OUT=...` line, before `sleep 15`. Parse JSON, check status.

2. **Verify fix:** Run tier-c-32 with clean state → expect PASS.

3. **LC-T32 revert-prove:** tier-c-32 script is NOT shared infrastructure (chaos-inject.sh would be). Revert-prove required only if chaos-inject.sh is modified.

4. **Commit:** `git commit -o scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh` in livetest repo.

5. **Write RESULTS.md** and send §13 STATUS_REPORT to pm-argus.

---

## §6 — Files to Modify

- `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh`
  - Add SPAWN_OUT validation (check JSON status ≠ FAILED)
  - Not shared infrastructure; no LC-T32 revert-prove needed

---

## §7 — Note on spawn mechanism

The livetest spawn uses a SHARED `.mcp.json` in `LIVETEST_DIR`. When spawn rc=2 (window collision):
- Window already exists (from prior stale run)
- No new token minted, no new .mcp.json update, no new Claude TUI launched
- Sidecar from PREVIOUS run may or may not be running
- `sidecar_pid_killed: true` in teardown = IDEMPOTENT (rc=0 or rc=1 both map to True)

---

— tier-d-w2-sidecar-kill-investigation, 2026-05-23 ~17:57Z CDT
