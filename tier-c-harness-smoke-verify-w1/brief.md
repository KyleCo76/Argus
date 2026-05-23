# Worker Brief — Tier C Harness §2.1.6 Smoke Verification (W1)

**Worker ID:** `tier-c-harness-smoke-verify-w1`
**Class:** Implementation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 30min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.6 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Wave:** 3 (depends on §2.1.1 spawn-primitive + §2.1.2 coordinator LANDED)
**Key reference:** Discovery verdict (`/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md`) — EXISTING-CAP-OK at N=10; harness must use distinct agent_ids

---

## §0 — Scope

Author `verify_multi_session_harness.sh` — smoke-test that runs minimal multi-session workflow end-to-end. **This is the iter-1 hard-gate test per Tier C DRAFT-1 §0.5** (smoke-PASS required BEFORE iter-1 driver dispatch).

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh` (executable; mode 0755)

## §1 — Pre-flight: verify §2.1.1 + §2.1.2 landed

```bash
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && \
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py && \
echo "PRE-FLIGHT OK"
```

If pre-flight fails: STATUS_REPORT to pm-argus + halt.

## §2 — Functional requirements (workflow per DRAFT-1 §2.1.6)

The smoke verify exercises minimal multi-session workflow:

1. **Pre-flight verification (script step):**
   - Livetest daemon HEALTHY (PID file + IPC sockets)
   - `$LIVETEST_DIR` is argus-v2-livetest path
   - tmux running
   - Aletheia root key present

2. **Spawn 2 test-PMs** via `livetest-multi-coordinator.py spawn --specs-json /tmp/smoke-specs.json`:
   ```json
   [{"role":"test-pm","name":"smoke-pm-a","parent_id":"test-ceo","scope":"pm-argus-scope"},
    {"role":"test-pm","name":"smoke-pm-b","parent_id":"test-ceo","scope":"pm-argus-scope"}]
   ```
   Expected: both ACTIVE within 60s; both windows visible at `livetest:smoke-pm-a` + `livetest:smoke-pm-b`

3. **Verify each PM claims own session:**
   - For each PM (smoke-pm-a, smoke-pm-b), invoke (or simulate) `argus-ctl claim-session --session-id smoke-sess-<n> --agent-id smoke-pm-<x>` with that PM's scope key
   - Expected: each PM holds claim independently; state.db has 2 rows
   - **Note:** since strategy-1 forbids fixture-runs against live daemon, this step may instead be operator-documented; document the verification path explicitly even if not auto-executed

4. **Cross-session messaging via REQUEST_INFO:**
   - smoke-pm-a sends REQUEST_INFO to smoke-pm-b via `mcp__hermes__send_message` (from within smoke-pm-a's TUI context; or simulate via tmux send-keys)
   - Expected: delivered (peer-PM symmetric route)
   - Document the verify procedure

5. **Teardown drops all 3 sessions cleanly:**
   - Call `livetest-multi-coordinator.py teardown --names "smoke-pm-a,smoke-pm-b"`
   - Verify: no orphan PIDs (`pgrep -f hermes-sidecar.*smoke-pm-` empty); no orphan tmux windows; no orphan Aletheia keyfiles

6. **Counter-test:** force a failure mid-spawn (e.g., name collision; spec includes both "smoke-pm-a" twice OR pre-create the window) → coordinator detects + reports FAILED status; teardown rolls back cleanly with no half-spawned state

7. **N=10 stress mini-validation (banked from discovery verdict §5.1 of relay):**
   - Spawn 10 distinct test-PMs via coordinator (specs auto-generated with unique names smoke-pm-1..smoke-pm-10)
   - Expected: all 10 ACTIVE within 60s; admin-list shows 10 + test-ceo + main-fleet agents
   - Teardown all 10 cleanly
   - **This revert-proves the discovery EXISTING-CAP-OK verdict** (static analysis predicted; smoke validates runtime; closes verdict caveat §8.4)

## §3 — Script structure (single-file shell; ~150-250 LoC)

```bash
#!/usr/bin/env bash
# verify_multi_session_harness.sh — Tier C §2.1.6 smoke verify
set -euo pipefail
# Sealed mandate: refuse if LIVETEST_DIR doesn't contain 'argus-v2-livetest'
# ...
SCENARIO="${1:-all}"  # all | spawn-2 | n10 | teardown-only
case "$SCENARIO" in
  spawn-2) ...; ;;
  n10) ...; ;;
  teardown-only) ...; ;;
  all) spawn_2_and_teardown; n10_and_teardown ;;
esac
# Per scenario: pre-flight; spawn; verify; teardown; report
```

## §4 — Pass criteria (script exit codes + structured output)

- RC=0 + final `{"verdict":"PASS","scenarios":[...],"timestamp":"..."}` on stdout
- RC=1 + `{"verdict":"FAIL","scenarios":[...],"failure":"<details>"}` on failure
- Each scenario emits intermediate JSON status to stderr (operator-debugging trail)

## §5 — Sealed mandates (script-side)

- Refuse to run if `$LIVETEST_DIR` unset or non-livetest
- Refuse to run if main-fleet agents would be affected (e.g., teardown only cleans names matching `^smoke-pm-` prefix)
- **A5 SEALED:** scrub any session_key bytes/hash/hex/break-glass-token-bytes from emitted JSON (no auth-credential evidence)
- Refuse to run if `LIVETEST_DATA_DIR` overlaps with main-fleet paths

## §6 — Counter-tests (document in TEST-EXERCISES.md)

1. Happy path: 2 PMs spawn + claim + REQUEST_INFO + teardown → PASS
2. Name collision: 2 PMs with same name → FAIL clean; rollback complete
3. Daemon-down mid-test: kill daemon between spawn 1 and spawn 2 → FAIL clean; partial state recovered on daemon respawn
4. Orphan-leak detection: post-teardown, no orphan PIDs/windows/keyfiles
5. N=10 stress: 10 unique-name PMs → all ACTIVE; clean teardown

## §7 — Disciplines

- **LC-T1:** absolute paths.
- **LC-T4:** verify §2.1.1 + §2.1.2 deliverables exist (pre-flight).
- **LC-T14:** Aletheia content-claim if minting keys from script context.
- **LC-T16:** stdout JSON shape consumed by future CI integration (§2.1.8 optional Wave 4).
- **A5 SEALED:** scrub auth credentials from all output surfaces.
- **Strategy 1:** the script IS designed for live-daemon execution (smoke verify by definition); however, this worker DOES NOT execute it — operator does. Worker's job is authoring + counter-test docs only.

## §8 — Pre-flight (step 1a)

```bash
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && \
test -x /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py && \
test -d /home/claude/Projects/argus-v2-livetest && \
test -f /home/claude/Projects/argus-v2-livetest/env.sh && \
command -v jq >/dev/null && \
echo "PRE-FLIGHT OK"
```

If `jq` not in PATH: fallback to `python3 -c "import json; ..."` for JSON parsing; document fallback in script header.

## §9 — §13 surface

When script + TEST-EXERCISES.md complete:
- **Primary:** Hermes STATUS_REPORT to pm-argus with file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.6 smoke-verify LANDED; Read /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh + /home/claude/Projects/kyle-projects/argus/tier-c-harness-smoke-verify-w1/TEST-EXERCISES.md`

After STATUS_REPORT trace_id confirmed, `exit` clean.

## §10 — Out of scope

- Do NOT execute the smoke against live daemon (Strategy 1; operator-procedure only).
- Do NOT author §2.1.1/§2.1.2/§2.1.4/§2.1.5/§2.1.7 (other workers).
- Do NOT modify daemon code.
- Do NOT spawn child agents.

## §11 — Commit discipline

`cd /home/claude/Projects/argus-v2-livetest && git commit -o bin/verify_multi_session_harness.sh -m "feat(tier-c/harness/w1): verify_multi_session_harness.sh — Tier C iter-1 hard-gate smoke (§2.1.6 PR-A)"`
