# Worker Brief — Tier C Harness §2.1.4 Chaos Toolkit (W1)

**Worker ID:** `tier-c-harness-chaos-toolkit-w1`
**Class:** Implementation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 30–45min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.4 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Wave:** 2 (depends on §2.1.1 spawn-primitive LANDED)

---

## §0 — Scope

Author `chaos-inject.sh` — failure-injection toolkit for §2.8 chaos engineering scenarios.

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh` (executable; mode 0755)

## §1 — Functional requirements (5 subcommands per DRAFT-1 §2.1.4)

1. **`chaos-inject.sh daemon-kill --pid <livetest-daemon-pid>`**:
   - SIGKILL the livetest daemon PID
   - Pre-verify: PID provided + PID file at `$LIVETEST_DAEMON_PID_FILE` (env.sh) matches provided PID OR explicit `--force` flag bypass
   - Refuse if PID == `$PROD_DAEMON_PID` (env.sh constant; refuse fail-closed)
   - Emit JSON: `{"action":"daemon-kill","pid":<pid>,"rc":0,"timestamp":"<iso>"}`

2. **`chaos-inject.sh sidecar-sigkill --agent-id <name>`**:
   - SIGKILL the sidecar process matching `pgrep -f "hermes-sidecar.*--agent-id <name>"`
   - Refuse if `<name>` matches main fleet agent (e.g., pm-argus, pm-hermes, tl-*) — explicit allow-list check for livetest-prefixed agent_ids only
   - Emit JSON: `{"action":"sidecar-sigkill","agent_id":"<name>","killed_pid":<pid>,"rc":0,"timestamp":"<iso>"}`

3. **`chaos-inject.sh db-corrupt --variant <truncate|locked|missing> [--db-path <path>]`**:
   - `--variant truncate`: truncate `<state.db>` to 0 bytes
   - `--variant locked`: hold SQLite write-lock from background Python process (return PID for later release)
   - `--variant missing`: rename `<state.db>` to `<state.db>.chaos-missing` (recoverable)
   - Default `--db-path` = `$ORCHESTRATOR_DATA_DIR/state.db` (from env.sh)
   - Refuse if db-path doesn't contain `argus-v2-livetest` (sanity check; refuse fail-closed)
   - Emit JSON per variant

4. **`chaos-inject.sh tmux-pane-sigterm --window <name>`**:
   - SIGTERM the process running in tmux window `livetest:<name>`
   - Refuse if window doesn't start with `livetest:` (sanity check)
   - Emit JSON

5. **`chaos-inject.sh filesystem-readonly --duration <seconds>`**:
   - `mount -o remount,ro $LIVETEST_DATA_DIR` for `<duration>` seconds
   - Restore with `mount -o remount,rw $LIVETEST_DATA_DIR` after sleep
   - **Note:** requires sudo; document in script header
   - Refuse if `$LIVETEST_DATA_DIR` unset OR contains `/` (root-fs guard) OR doesn't contain `argus-v2-livetest`
   - Emit JSON

## §2 — Sealed mandates (CRITICAL — refuse-to-run gates)

These checks fire at script entry BEFORE any destructive operation:

```bash
# Mandate 1: LIVETEST_DATA_DIR must be set
[ -z "${LIVETEST_DATA_DIR:-}" ] && { echo "FATAL: LIVETEST_DATA_DIR unset" >&2; exit 1; }

# Mandate 2: LIVETEST_DATA_DIR must contain 'argus-v2-livetest'
[[ "$LIVETEST_DATA_DIR" != *"argus-v2-livetest"* ]] && { echo "FATAL: LIVETEST_DATA_DIR not livetest path" >&2; exit 1; }

# Mandate 3: LIVETEST_DATA_DIR must NOT be / or /home or /etc or /var etc.
case "$LIVETEST_DATA_DIR" in
  /|/home|/home/claude|/etc|/var|/usr|/opt|/root|/tmp) echo "FATAL: LIVETEST_DATA_DIR is system path" >&2; exit 1 ;;
esac

# Mandate 4: refuse against prod daemon PID
[ "${PID:-}" = "${PROD_DAEMON_PID:-}" ] && { echo "FATAL: PID matches PROD_DAEMON_PID" >&2; exit 1; }
```

**Failure-mode:** if ANY mandate fails, script exits non-zero with clear stderr; NO destructive ops proceed. Sealed contract — must NEVER be bypassed.

## §3 — Counter-tests (document in TEST-EXERCISES.md)

For each chaos op, document the REVERT-PROVE recovery path:

1. **daemon-kill counter-test:** after daemon-kill, run `livetest-daemon-start.sh` → daemon respawns; sessions reregister (banked Bug #18 REREGISTER_PING).
2. **sidecar-sigkill counter-test:** after sidecar SIGKILL, the TUI session detects + retries → REREGISTER_PING fires within ~30s OR TUI exits gracefully.
3. **db-corrupt counter-test (truncate):** restore from backup (`cp $LIVETEST_DATA_DIR/orchestrator/state.db.backup $LIVETEST_DATA_DIR/orchestrator/state.db`) → ops resume.
4. **db-corrupt counter-test (missing):** rename `state.db.chaos-missing` back to `state.db` → ops resume.
5. **tmux-pane-sigterm counter-test:** re-spawn same agent with same name → re-registers cleanly (existing scenario class).
6. **filesystem-readonly counter-test:** script auto-reverts after `<duration>` sleep; on-failure operator runs `mount -o remount,rw <livetest-data-dir>` manually.

These are OPERATOR procedures; do NOT execute them as part of worker scope.

## §4 — Safety mandates (script-side; not just operator-side)

- **Refuse to run** if any sealed mandate fails (§2)
- **Refuse to run** as root user UNLESS explicit `--allow-root` flag (filesystem-readonly may require sudo for `mount`, but other ops should run as `claude`)
- **Refuse to run** if `/proc/$PROD_DAEMON_PID` exists AND matches `--pid` argument (double-check; prod-protect)
- **Refuse to run** if `LIVETEST_DIR` doesn't exist (env not sourced)

## §5 — Disciplines (carry from Tier B + V2)

- **LC-T1:** absolute paths everywhere.
- **LC-T4:** verify binaries exist (`pgrep`, `kill`, `mount`, `sqlite3` for locked variant) pre-flight.
- **LC-T19:** variable rebinding — use `_` prefix for script-locals (`_PID`, `_VARIANT`, etc.).
- **A5 SEALED:** chaos toolkit must NEVER log keyfile bytes or token bytes — even if a daemon dump shows them, scrub before evidence.
- **Strategy 1 dual-prong:** no pytest; operator procedures only.
- **LC-PR-A:** counter-tests are revert-prove path.

## §6 — Pre-flight (step 1a)

```bash
test -d /home/claude/Projects/argus-v2-livetest && \
test -f /home/claude/Projects/argus-v2-livetest/env.sh && \
command -v pgrep >/dev/null && \
command -v sqlite3 >/dev/null && \
echo "PRE-FLIGHT OK"
```

## §7 — §13 surface

When script + TEST-EXERCISES.md complete:
- **Primary:** Hermes STATUS_REPORT to pm-argus with file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.4 chaos-toolkit LANDED; Read /home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh + /home/claude/Projects/kyle-projects/argus/tier-c-harness-chaos-toolkit-w1/TEST-EXERCISES.md`

After STATUS_REPORT trace_id confirmed, `exit` clean.

## §8 — Out of scope

- Do NOT author §2.1.1, §2.1.2, §2.1.5, §2.1.6, §2.1.7 (other workers).
- Do NOT execute the chaos toolkit live (Strategy 1; no fixture-runs; the toolkit is OPERATOR-EXECUTED later during §2.8 scenarios).
- Do NOT modify livetest daemon source.
- Do NOT spawn child agents.

## §9 — Commit discipline

`cd /home/claude/Projects/argus-v2-livetest && git commit -o bin/chaos-inject.sh -m "feat(tier-c/harness/w1): chaos-inject.sh — failure-injection toolkit (§2.1.4 PR-A)"`
