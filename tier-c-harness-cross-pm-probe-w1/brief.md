# Worker Brief — Tier C Harness §2.1.5 Cross-PM API Probe (W1)

**Worker ID:** `tier-c-harness-cross-pm-probe-w1`
**Class:** Implementation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 30–45min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.5 + §2.9 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Wave:** 2 (depends on §2.1.1 spawn-primitive LANDED)

---

## §0 — Scope

Author `cross-pm-api-probe.py` — Python helper that exercises the LC-T18 cross-PM scope boundary (peer-PM access to Argus surface via process-launch + Hermes substrate).

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py` (executable; mode 0755; shebang `#!/usr/bin/env python3`)

## §1 — Background: LC-T18 boundary (read before authoring)

Per banked `feedback_hermes_argus_role_boundary_architecture`:
- Hermes = messaging CORE (wake-pump + injection + storage)
- Argus = messaging ROUTER (CLI surface; session state.db)
- Inter-op via Hermes-plugin-FOR-Argus, NOT in-process API in Argus itself
- Cross-PM access to Argus surface is via:
  1. **Process-launch**: peer-PM invokes `argus-ctl <subcommand>` with own scope key against Argus session — auth gate rejects cross-scope
  2. **Hermes substrate**: peer-PM sends `REQUEST_INFO` to pm-argus via `mcp__hermes__send_message` — symmetric peer-PM route per banked `feedback_request_info_peer_pm_routes`

The probe exercises BOTH paths.

## §2 — Functional requirements

1. **Setup helpers:**
   - `mint_test_scope_key(scope: str, name: str) -> str`: mint a test-scope Aletheia key for the probe (writes to `~/.aletheia-livetest/keys/probe-<name>.key`; mode 0400; via `aletheia` CLI or direct sqlite3 insert depending on what works against `$ALETHEIA_DB_PATH`)
   - `setup_two_pm_scopes() -> dict[str, str]`: mint 2 PM-scoped keys (`pm-argus-scope-test`, `pm-hermes-scope-test`); returns dict `{scope_name → keyfile_path}`

2. **Probe operations (run against livetest env; document, do NOT auto-execute):**
   - `probe_argus_ctl_cross_scope(peer_key_path: str, target_session: str) -> dict`:
     - Invoke each of: `argus-ctl heartbeat --session-id <target> --agent-id <peer>`, `release-session`, `claim-session`, `force-release-primary`
     - Use peer-PM key (NOT target's own scope key)
     - Capture RC + stderr + state.db delta
     - Expected: ALL ops reject with auth failure (cross-scope; banked Tier B §2.4)
   - `probe_hermes_request_info(peer_agent_id: str, target_agent_id: str, payload: str) -> dict`:
     - Send REQUEST_INFO via `mcp__hermes__send_message` from peer to target
     - Capture trace_id + delivery status
     - Expected: delivered (peer-PM symmetric route)
   - `probe_hermes_status_report_rejection(peer_agent_id: str, target_agent_id: str) -> dict`:
     - Attempt STATUS_REPORT from peer to target (sibling, not parent)
     - Expected: rejected (symmetric hierarchy enforcement)
   - `probe_hermes_task_assign_rejection(peer_agent_id: str, target_agent_id: str) -> dict`:
     - Attempt TASK_ASSIGN from peer to target (no parent→child rel)
     - Expected: rejected (downward-only TASK_ASSIGN enforcement)

3. **Reporting:**
   - Module-level `_log = logging.getLogger(__name__)` per banked `feedback_argus_module_logger_naming_convention`
   - All probe ops emit structured JSON to stdout (one line per op) for §2.9 scenario consumption
   - Stderr for diagnostic logs only
   - **A5 SEALED:** scrub any Aletheia keyfile bytes/hex/token-bytes/session-key-bytes from captured stderr before evidence emission

4. **CLI entry point:**
   - `python3 cross-pm-api-probe.py setup` → mints 2 test scope keys; emits keyfile paths
   - `python3 cross-pm-api-probe.py probe-cross-scope --peer-key <path> --target-session <id>` → runs CLI probe ops
   - `python3 cross-pm-api-probe.py probe-hermes --peer-id <id> --target-id <id>` → runs Hermes probe ops
   - `python3 cross-pm-api-probe.py teardown` → cleans up test scope keys (refuses to touch keys outside `~/.aletheia-livetest/keys/probe-*.key`)

5. **Safety guards (refuse if):**
   - `$LIVETEST_DIR` unset / non-livetest
   - `$ALETHEIA_DB_PATH` doesn't contain `argus-v2-livetest`
   - `target_session` resembles main-fleet session ID (heuristic: starts with `sess-prod-` or matches known main-fleet patterns)
   - peer_key_path or target outside livetest scope

## §3 — Counter-tests (document in TEST-EXERCISES.md)

REVERT-PROVE auth gate behaves correctly:
1. Cross-scope probe: peer_key WRONG → reject (cross-scope); peer_key=target's OWN scope → succeeds (same scope; revert-prove auth gate works)
2. REQUEST_INFO: peer→target with valid hierarchy (sibling-or-cross-PM) → delivered; with no relationship → check Hermes route table
3. STATUS_REPORT: peer→target (sibling) → reject; target→target's parent → succeed (revert-prove upward route works)
4. TASK_ASSIGN: peer→target (no parent rel) → reject; parent→child → succeed (revert-prove downward route works)

## §4 — Disciplines

- **LC-T1:** absolute paths.
- **LC-T4:** verify imports + `argus-ctl` binary + `mcp__hermes__send_message` invokable from Python via subprocess OR script-context-MCP.
- **LC-T14:** Aletheia key content-claim (NEVER pass path); applies to probe's own bootstrap + any setup ops the probe performs.
- **LC-T16:** stdout JSON shape consumed by §2.9 scenarios; design for §2.9 forward-compat.
- **LC-T18:** Hermes-Argus boundary IS the test subject; understand boundary before authoring.
- **LC-T19:** module-level `_log` underscore-prefix.
- **A5 SEALED:** scrub keyfile bytes / session-key bytes / break-glass-token bytes from all evidence + stderr.
- **Strategy 1:** no pytest; operator-procedure docs only.

## §5 — Pre-flight

```bash
test -d /home/claude/Projects/argus-v2-livetest && \
test -f /home/claude/Projects/argus-v2-livetest/env.sh && \
command -v python3 >/dev/null && \
command -v argus-ctl >/dev/null && \
echo "PRE-FLIGHT OK"
```

If `argus-ctl` not in PATH: STATUS_REPORT to pm-argus + halt (Argus CLI is a hard precondition).

## §6 — §13 surface

When probe + TEST-EXERCISES.md complete:
- **Primary:** Hermes STATUS_REPORT to pm-argus with file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.5 cross-pm-probe LANDED; Read /home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py + /home/claude/Projects/kyle-projects/argus/tier-c-harness-cross-pm-probe-w1/TEST-EXERCISES.md`

After STATUS_REPORT trace_id confirmed, `exit` clean.

## §7 — Out of scope

- Do NOT execute probe ops against live daemon (Strategy 1; no fixture-runs).
- Do NOT author chaos toolkit / coordinator / smoke / docs (other waves).
- Do NOT modify Argus or Hermes daemon code.
- Do NOT spawn child agents.

## §8 — Commit discipline

`cd /home/claude/Projects/argus-v2-livetest && git commit -o bin/cross-pm-api-probe.py -m "feat(tier-c/harness/w1): cross-pm-api-probe.py — LC-T18 boundary probe (§2.1.5 PR-A)"`
