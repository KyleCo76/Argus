#!/bin/bash
# Launch tier-c-iter-3-fix-queue-w1 — sonnet 4.6 PR-A class worker (iter-3 fix-queue)
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-2 + iter-3 Path A authorize 2026-05-23 18:00Z.
# Pattern: modeled on launch-tier-c-iter-1-fix-queue-w1.sh; iter-3 fix scope (P1-P4 livetest-only).

set -e

AGENT_ID="tier-c-iter-3-fix-queue-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-fix-queue-worker-brief.md"
ITER2_RESULTS_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md"
ITER2_ELEVATION_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-section-13-elevation-to-ceo.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-2-iter-3-authorize.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER2_RESULTS_FILE" "$ITER2_ELEVATION_FILE" "$CEO5_STAMP_FILE" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" "$LIVETEST_DIR/scenarios/tier-c/tier-c-08-session-key-continuity-daemon-restart-run.sh" "$LIVETEST_DIR/scenarios/tier-c/tier-c-27-concurrency-break-glass-mint-race-run.sh" "$LIVETEST_DIR/scenarios/tier-c/tier-c-31-chaos-daemon-sigkill-mid-claim-run.sh" "$LIVETEST_DIR/scenarios/tier-c/tier-c-37-chaos-daemon-restart-with-active-claims-run.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable (P1 _auth from iter-1 still imports)..."
.venv/bin/python -c "import argus.ctl._auth, sqlite3" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] LC-T22 EXTENSION semantic audit preview..."
DAEMON_KILL_SCRIPTS=$(grep -lE "kill.*daemon|daemon.*kill|sigkill.*daemon|orchestrator-ctl.*down" "$LIVETEST_DIR/scenarios/tier-c/"tier-c-*.sh 2>/dev/null | xargs -n1 basename 2>/dev/null)
echo "       Found daemon-kill scenarios:"
echo "$DAEMON_KILL_SCRIPTS" | sed 's/^/         /'

echo "[1d/8] argus-ctl 4 target subcommands installed..."
for cmd in claim-session release-session rotate-break-glass force-release-primary; do
    argus-ctl "$cmd" --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl $cmd missing" >&2; exit 1; }
done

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
echo "[6/8] Session: $SESSION_ID (sonnet 4.6)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-c-iter-3-fix-queue-w1, a sonnet 4.6 PR-A class WORKER (iter-3 fix-queue). Parent: pm-argus.

Mission: land iter-3 4-priority fix-queue + smoke-PASS. Project ≥36/42 (≥85.7%) iter-3 PASS rate post-driver execution. Tier C SETTLE candidate at iter-3 §13. CEO #5 §13 STAMP iter-2 + Path A iter-3 authorized.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-fix-queue-worker-brief.md

Brief structure: §0 identity + Aletheia bootstrap · §1 pre-flight (8 checks) · §2 P1 LC-T22 EXTENSION tier-c-08 relocation · §3 P2 chaos cleanup() traps for 31/37 · §4 P3 tier-c-27 race investigation · §5 P4 tier-c-18 dup_rejected · §6 commit + smoke-PASS · §7 §13 surface · §8 sealed disciplines · §9 timeline ~15-30min · §10 iter-3 driver handoff.

CRITICAL inputs (read AS NEEDED):
  - Iter-2 driver Phase D: /home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md
  - Iter-2 §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-section-13-elevation-to-ceo.md
  - CEO #5 §13 STAMP iter-2: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-2-iter-3-authorize.md
  - MANIFEST.txt (P1 target): /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt
  - tier-c-08/27/31/37/18 scripts: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-3-fix-queue-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture/log/print session_key/break-glass-token bytes/hash/hex anywhere.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T22 EXTENSION DOCTRINE (CEO BANK NOW; n=2 ratified): semantic chaos classification — ANY scenario that kills daemon at any point MUST be at end of execution, regardless of name keyword. P1 audit via grep + semantic analysis.

CRITICAL — Iter-N §13 HYPOTHESES DOCTRINE (CEO BANK NOW; n=2 ratified): §13 elevation diagnoses are hypotheses; if fix-attempt reveals different root cause, INVESTIGATE + document; don't force-fit. Authority to broaden investigation.

CRITICAL — Sonnet 4.6 substantive-fix velocity DOCTRINE (n=5 ratified): 0.10-0.15x scope-feel ETA. Pre-flight thoroughness > velocity; quality > speed.

CRITICAL — Worker self-applies banked doctrines (PATTERN n=2; CEO ratified): cite + apply relevant doctrines from memory without prompting (LC-T16, LC-T19, LC-T21, LC-T22 EXTENSION, sqlite-NULL-distinct, etc.).

CRITICAL — PM commit -o flag ALWAYS (per feedback_pm_commit_always_use_dash_o_flag): use `git commit -o <paths>` with explicit fix-queue artifact paths.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+): send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

PR-A class commit authority: worker has DIRECT commit authority for fix-queue artifacts (livetest repo). Suggested template in brief §6.1.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Brief §1 pre-flight (8 checks; fail-fast)
4. Brief §2 P1: LC-T22 EXTENSION audit + MANIFEST tier-c-08 relocation
5. Brief §3 P2: daemon cleanup() traps in 31/37
6. Brief §4 P3: tier-c-27 race investigation + fix-or-classify
7. Brief §5 P4: tier-c-18 dup_rejected fix-or-defer
8. Brief §6 commit (-o flag) + smoke-PASS forward verification
9. Brief §7 §13 STATUS_REPORT to pm-argus + write fix-queue-results.md
10. Worker exits cleanly post-§13

Quality > velocity. ETA ~15-30min per brief §9.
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
