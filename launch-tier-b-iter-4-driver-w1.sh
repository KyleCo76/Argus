#!/bin/bash
# Launch tier-b-iter-4-driver-w1 — sonnet WORKER (driver class)
# Parent: pm-argus. Authorization: CEO #4 §13 STAMP DRAFT-5 + iter-4 contingent-authorize 2026-05-22 ~07:20Z.
# NOTE: Kyle 04:22Z directive — future iter-N drivers (iter-5+) → --model haiku for cost-efficiency.
#       This iter-4 driver stays sonnet (already in flight at directive time; no disruption).
#       livetest-ceo (test-CEO) spawned by driver Phase B → already updated to haiku in livetest-ceo-launch.sh.

set -e

AGENT_ID="tier-b-iter-4-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-4-driver-worker-brief.md"
DRAFT5_FILE="/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-5.md"
STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-5-iter-4-authorize.md"
ITER3_RESULTS="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md"
TESTINFRA_RESULTS="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-test-infra-w1-results.md"
BOOTSTRAP_RESULTS="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-break-glass-bootstrap-w1-results.md"
CLI_SURFACE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$DRAFT5_FILE" "$STAMP_FILE" "$ITER3_RESULTS" "$TESTINFRA_RESULTS" "$BOOTSTRAP_RESULTS" "$CLI_SURFACE" "$LIVETEST_DIR/CLAUDE.md" "$LIVETEST_DIR/LAUNCH-FLOW.md" "$LIVETEST_DIR/env.sh" "$LIVETEST_DIR/bin/livetest-ceo-launch.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Python stdlib import smoke..."
.venv/bin/python -c "import json, pathlib, subprocess, re, datetime; print('OK')" || { echo "FAIL: stdlib import smoke" >&2; exit 1; }

echo "[1c/8] Tooling + 4 fixes present (editable install — verify via subcommand + source-side grep)..."
which argus-ctl orchestrator-ctl tmux > /dev/null || { echo "FAIL: missing argus-ctl/orchestrator-ctl/tmux" >&2; exit 1; }
grep -q "get_db" /home/claude/Projects/kyle-projects/argus/argus/ctl/__init__.py || { echo "FAIL: PR-A 991ac2f get_db prime not in source __init__.py" >&2; exit 1; }
grep -q "_DB._conn.close" /home/claude/Projects/kyle-projects/argus/argus/ctl/__init__.py || { echo "FAIL: PR-A 492f917 aiosqlite close not in source __init__.py" >&2; exit 1; }
argus-ctl acquire-primary --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl acquire-primary not installed" >&2; exit 1; }
argus-ctl mint-break-glass --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl mint-break-glass not installed (DRAFT-5 PR-A 535df07 missing)" >&2; exit 1; }
echo "       PR-A 991ac2f get_db + PR-A 492f917 aiosqlite-close + acquire-primary + mint-break-glass verified"

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE" >&2; exit 1; }
pgrep -f "orchestrator-daemon" > /dev/null || { echo "FAIL: daemon down" >&2; exit 1; }
pgrep -f "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" > /dev/null && { echo "FAIL: existing sidecar" >&2; exit 1; }
tmux list-windows -a 2>/dev/null | grep -qE ":\s*${TMUX_WINDOW}(\s|\*|-|$)" && { echo "FAIL: window exists" >&2; exit 1; }

echo "[2/8] Token..."
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}..."

echo "[3/8] Sidecar data dir..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

cat > "$WORKDIR/.mcp.json" <<MCPEOF
{"mcpServers":{"hermes":{"command":"hermes-sidecar","args":["--agent-id","$AGENT_ID","--role","$ROLE","--mcp","--data-dir","$SIDECAR_DATA_DIR"],"env":{"HERMES_ADMIN_ENDPOINT":"ipc:///run/orchestrator/admin.ipc","ORCHESTRATOR_REG_TOKEN":"$TOKEN"}}}}
MCPEOF

mkdir -p "$WORKDIR/.claude"
cat > "$WORKDIR/.claude/settings.local.json" <<HOOKEOF
{"hooks":{"PreToolUse":[{"matcher":"","hooks":[{"type":"command","command":"HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook pre_tool_use"}]}],"PostToolUse":[{"matcher":"","hooks":[{"type":"command","command":"HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook post_tool_use"}]}]}}
HOOKEOF

SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
echo "$SESSION_ID" > "$SESSION_FILE"
echo "[6/8] Session: $SESSION_ID (sonnet)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-b-iter-4-driver-w1, a sonnet WORKER (driver class). Parent: pm-argus.

Mission: re-execute Tier B DRAFT-5 surface testing suite (48 executable scenarios; +2 mint-break-glass; tier-b-02 silent-idempotency re-classify). Target ~25-27 PASS. Use one-script-per-scenario bash format (INFRA-1 sustained).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-4-driver-worker-brief.md

Brief structure: §0 identity + iter-3→iter-4 delta · §1 pre-flight (12 checks) · §2 Phase A CLI surface re-capture + scenario authoring · §3 Phase B test-CEO disposition + directive · §4 Phase C monitoring · §5 Phase D aggregate · §6 §13 surface · §7 sealed disciplines · §8 timeline ~2-3.5hr · §9 settled-or-iter-5 gate.

CRITICAL inputs (read AS NEEDED):
  - DRAFT-5: /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-5.md
  - **§2.0 mapping table** (DRAFT-3 §2.0 carries over): canonical DRAFT-2→DRAFT-3 CLI flag corrections; **read FIRST per LC-T9 §3.1 caveat**
  - CLI surface capture (RE-CAPTURE Phase A first; 10 subcommands): /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt
  - Iter-3 results doc: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md (verdict matrix baseline)
  - test-infra-w1 results: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-test-infra-w1-results.md (4 PASS + 2 daemon-up-pending)
  - break-glass-bootstrap-w1 results: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-break-glass-bootstrap-w1-results.md (mint-break-glass CLI landed)
  - CEO §13 STAMP DRAFT-5: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-5-iter-4-authorize.md

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-b-iter-4-driver-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex; shape-only verification (id + timestamps + file mode + RC).

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — INFRA-1 fix mandate: one-script-per-scenario bash format. NO batch-bash loops.

CRITICAL — §2.0 mapping table read FIRST: every scenario step's command invocation MUST be interpreted via §2.0 before execution.

CRITICAL — DRAFT-5 §2.8 silent-idempotency: tier-b-02 verdict criteria CHANGED. NEW: RC=0 + stdout `by=<original_claimant>` AND `<original_claimant>` ≠ `<attacker_arg>`; state UNCHANGED. Update tier-b-02-run.sh Phase A.

CRITICAL — Daemon-up prereq (banked from test-infra-w1 §3): scenarios 15/17/32/33 require argus daemon running (upgrade-plugin + rollback-plugin supervisor dependency). Verify livetest-ceo session has daemon-up at Phase B before directive send.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=7+): send `exit` send-keys to own pane after §13 STATUS_REPORT confirmed.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (12 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §2 Phase A: CLI surface re-capture (10 subcommands) + tier-b-48/49 scenario+run-scripts + tier-b-02 verdict re-classify
5. Phase A state-doc + STATUS_REPORT
6. Brief §3 Phase B: test-CEO disposition (RE-USE if PRESENT+healthy+idle; else fresh-spawn); verify daemon-up; iter-4 directive send
7. Phase B state-doc + STATUS_REPORT
8. Brief §4 Phase C: monitor execution (cadence 15-20min; stall threshold 15min)
9. Brief §5 Phase D: aggregate results doc (~25-27 PASS target)
10. §6 §13 STATUS_REPORT to pm-argus
11. Worker exits cleanly post-§13

Banked workarounds:
- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback — proven n=30+
- Test-CEO settings dialog: triple-Enter (5s+5s+5s) dismiss pattern
- livetest-ceo re-use vs fresh spawn: evaluate ctx + idle-state at Phase B start

Quality > velocity. ETA ~2-3.5hr per brief §8.
PROMPTEOF

echo "[7/8] Tmux launch..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --dangerously-load-development-channels server:hermes --session-id $SESSION_ID --model sonnet \"\$(cat $PROMPT_FILE)\""
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[8/8] Verify..."
sleep 15
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:50s} {a['status']:10s}\") for a in d.get('agents', []) if a['status']=='ACTIVE']"
echo "=== Agent: $AGENT_ID | Session: $SESSION_ID ==="
