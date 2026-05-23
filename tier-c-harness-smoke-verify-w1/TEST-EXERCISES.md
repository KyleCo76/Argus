# TEST-EXERCISES.md — Tier C §2.1.6 Smoke Verify Counter-Tests

**Worker:** tier-c-harness-smoke-verify-w1  
**Scope:** Operator procedures for `verify_multi_session_harness.sh` — happy paths, counter-tests, failure modes  
**Strategy:** Strategy-1 (no auto-execution by worker; operator executes against live livetest daemon during iter-1 readiness check)

---

## Prerequisites (all exercises)

```bash
# 1. Source livetest environment
source /home/claude/Projects/argus-v2-livetest/env.sh

# 2. Livetest daemon must be running
cat "${LIVETEST_DIR}/run/orchestrator-livetest/daemon.pid"  # PID must be alive

# 3. tmux server must be running
tmux info >/dev/null && echo "tmux OK"

# 4. Confirm NOT prod daemon
# verify PID above != PROD_DAEMON_PID (965405)
```

---

## Exercise 1 — Happy Path (scenario: spawn-2)

**Purpose:** 2 test-PMs spawn, each claims own session, REQUEST_INFO routed peer-to-peer, teardown leaves no orphans.

### Steps

```bash
# Run smoke script (spawn-2 scenario only)
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh spawn-2
```

Expected stdout (RC=0):
```json
{"verdict":"PASS","scenarios":[{"name":"spawn_2","verdict":"PASS"}],"timestamp":"..."}
```

**Manual session-claim verification** (run from each agent's tmux pane after ACTIVE):

```bash
# In livetest:smoke-pm-a pane:
argus-ctl claim-session --session-id smoke-sess-1 --agent-id smoke-pm-a

# In livetest:smoke-pm-b pane:
argus-ctl claim-session --session-id smoke-sess-2 --agent-id smoke-pm-b

# Verify 2 independent rows (from any pane):
sqlite3 "${LIVETEST_DIR}/data/argus/argus.db" \
  'SELECT agent_id, session_id FROM sessions WHERE agent_id LIKE "smoke-pm-%" ORDER BY agent_id;'
# Expected: smoke-pm-a | smoke-sess-1
#           smoke-pm-b | smoke-sess-2
```

**Manual REQUEST_INFO verification** (step 4 operator procedure):

```bash
# In livetest:smoke-pm-a pane, call via MCP tool:
#   mcp__hermes__send_message(
#     target="smoke-pm-b",
#     message_type="REQUEST_INFO",
#     payload="smoke-ping"
#   )
# Expected: Hermes returns {"status":"queued","trace_id":"..."}
# Verify: livetest:smoke-pm-b pane shows incoming wake notification or
#         mcp__hermes__read_message returns the smoke-ping payload
```

**Expected result:** RC=0, PASS JSON, no orphan PIDs/windows/keyfiles post-teardown.

---

## Exercise 2 — Name Collision (scenario: counter)

**Purpose:** Coordinator rejects duplicate agent names before any spawn occurs; rollback leaves no half-spawned state.

### Steps

```bash
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh counter
```

Expected stdout (RC=0):
```json
{"verdict":"PASS","scenarios":[{"name":"counter_test","verdict":"PASS"}],"timestamp":"..."}
```

**What to observe:**
1. Script stderr shows `collision_rejected` step before any tmux window creation
2. No `livetest:smoke-pm-a` window appears in `tmux list-windows -t livetest`
3. No keyfile at `~/.aletheia-livetest/keys/smoke-pm-a.key`
4. No sidecar PID for `smoke-pm-a` (`pgrep -f "hermes-sidecar.*smoke-pm-a"` returns empty)

**Failure indicator:** If coordinator exits 0 AND returns JSON without `"error"` key, the deduplication gate is broken — escalate to pm-argus immediately.

---

## Exercise 3 — Daemon-Down Mid-Test

**Purpose:** Killing the livetest daemon between spawn and teardown results in clean FAIL (not hang); partial state recovered on daemon respawn.

### Steps

```bash
# Step 1: start smoke script in background, capturing PID
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh spawn-2 &
_SMOKE_PID=$!

# Step 2: after "spawn_called" appears in stderr, kill livetest daemon
_DPID=$(cat "${LIVETEST_DIR}/run/orchestrator-livetest/daemon.pid")
kill -9 "$_DPID"

# Step 3: observe smoke script behavior
wait $_SMOKE_PID; echo "RC=$?"
```

**Expected result:** RC=1, FAIL JSON with `failure` field indicating ACTIVE timeout or teardown failure. Script must NOT hang indefinitely (coordinator has 10s ctl timeout + 60s status timeout → exits within ~90s).

**Recovery verification:**

```bash
# Respawn daemon
/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh

# Run teardown-only to recover partial state
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh teardown-only

# Verify orphan-free state
pgrep -f "hermes-sidecar.*smoke-pm-" | wc -l   # Expected: 0
tmux list-windows -t livetest -F "#{window_name}" 2>/dev/null | grep "^smoke-pm-" | wc -l  # Expected: 0
ls ~/.aletheia-livetest/keys/smoke-pm-*.key 2>/dev/null | wc -l  # Expected: 0
```

---

## Exercise 4 — Orphan-Leak Detection (teardown-only audit)

**Purpose:** After any test run, verify `teardown-only` cleans all smoke-pm-* residue with no leaks.

### Steps

```bash
# Run teardown-only (idempotent; safe to run even when no agents spawned)
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh teardown-only

# Manual orphan audit (run all three checks):

# 1. Sidecar PIDs
echo "=== Orphan sidecar PIDs ==="
pgrep -fl "hermes-sidecar.*smoke-pm-" || echo "CLEAN"

# 2. tmux windows
echo "=== Orphan tmux windows ==="
tmux list-windows -t livetest -F "#{window_name}" 2>/dev/null | grep "^smoke-pm-" || echo "CLEAN"

# 3. Aletheia keyfiles
echo "=== Orphan keyfiles ==="
ls ~/.aletheia-livetest/keys/smoke-pm-*.key 2>/dev/null || echo "CLEAN"

# 4. Sidecar IPC dirs
echo "=== Orphan sidecar dirs ==="
ls -d "${LIVETEST_DIR}/run/orchestrator-livetest/sidecars/smoke-pm-"* 2>/dev/null || echo "CLEAN"
```

**Expected result:** All four checks return "CLEAN". Any non-empty result indicates a leaked resource.

**A5 audit:** confirm no keyfile content appears in any log:

```bash
# Verify no auth credential bytes in livetest logs (spot-check)
grep -rn "session_key\|reg_token\|break.glass" "${LIVETEST_DIR}/logs/smoke-pm-"*.log 2>/dev/null | wc -l
# Expected: 0
```

---

## Exercise 5 — N=10 Stress (scenario: n10)

**Purpose:** Runtime-confirm discovery verdict EXISTING-CAP-OK (§8.4 static-analysis caveat). Spawn 10 distinct test-PMs, verify all ACTIVE, tear down cleanly.

### Steps

```bash
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh n10
```

Expected stdout (RC=0):
```json
{"verdict":"PASS","scenarios":[{"name":"n10_stress","verdict":"PASS"}],"timestamp":"..."}
```

**Expected stderr milestones (in order):**
1. `"step":"spawn_called","n":10` — coordinator fans out all 10 concurrently
2. `"step":"active_check","active":10,"expected":10` — all 10 ACTIVE within 60s
3. `"step":"teardown_clean","n":10,"verdict":"PASS"` — clean teardown

**Additional manual admin-list verification** (while agents are ACTIVE):

```bash
# From any shell with orchestrator-ctl in PATH:
orchestrator-ctl \
  --endpoint "ipc://${LIVETEST_DIR}/run/orchestrator-livetest/admin.ipc" \
  agent-list | grep "smoke-pm-" | wc -l
# Expected: 10
```

**What this closes:** Discovery verdict §8.4 "static analysis only" caveat. A PASS here confirms N=10 concurrent sessions work at runtime:
- ZMQ ROUTER multiplexes 10 DEALER connections without HWM pressure
- Admin REP serializes 10 ctl queries within the 5s timeout
- asyncio single-thread event loop handles 10 REGISTER messages without contention
- 10 distinct agent_ids produce 10 distinct routing_ids (no ROUTER_HANDOVER collision)

**Failure triage:**

| Symptom | Likely cause |
|---------|-------------|
| `active_check` shows < 10 | Token TTL expired before some Claude TUIs booted; retry with fresh daemon state |
| Teardown orphan detected | Sidecar process survived coordinator teardown; manually `kill -9 $(pgrep -f "hermes-sidecar.*smoke-pm-")` |
| Coordinator spawn error | `orchestrator-ctl spawn` limit or admin queue overflow — check daemon logs |

---

## Exercise 6 — Full Regression (scenario: all)

**Purpose:** Run all three scenarios in sequence as a single pass/fail gate — the iter-1 hard-gate check.

### Steps

```bash
/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh all 2>/tmp/smoke-debug.json
echo "Exit code: $?"
```

Expected stdout (RC=0):
```json
{"verdict":"PASS","scenarios":[
  {"name":"spawn_2","verdict":"PASS"},
  {"name":"counter_test","verdict":"PASS"},
  {"name":"n10_stress","verdict":"PASS"}
],"timestamp":"..."}
```

**Iter-1 readiness gate:** If the above is observed, the smoke hard-gate is cleared and the iter-1 driver (`verify_iter1_driver.sh`) may be dispatched.

---

## Sealed Mandate Verification

These checks confirm the script refuses to operate against main-fleet:

```bash
# Test 1: unset LIVETEST_DIR
(unset LIVETEST_DIR; /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh all)
# Expected: RC=1, {"verdict":"FAIL","failure":"LIVETEST_DIR unset..."}

# Test 2: LIVETEST_DIR points to non-livetest path
(LIVETEST_DIR=/tmp; /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh all)
# Expected: RC=1, {"verdict":"FAIL","failure":"LIVETEST_DIR must contain argus-v2-livetest..."}

# Test 3: LIVETEST_DATA_DIR overlaps main-fleet
(LIVETEST_DATA_DIR=/home/claude/.local/share/argus; /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh all)
# Expected: RC=1, {"verdict":"FAIL","failure":"LIVETEST_DATA_DIR overlaps main-fleet path..."}

# Test 4: PROD_DAEMON_PID matches running daemon (simulated)
# Not safe to run in livetest environment; rely on deploy-time guard in spawn.sh
```
