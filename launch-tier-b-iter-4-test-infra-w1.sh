#!/bin/bash
# Launch tier-b-iter-4-test-infra-w1 — sonnet WORKER
# Parent: pm-argus. Authorization: CEO #4 §13 STAMP iter-3 Option A 2026-05-22 ~06:55Z.

set -e

AGENT_ID="tier-b-iter-4-test-infra-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-4-test-infra-worker-brief.md"
STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md"
ITER3_RESULTS="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$STAMP_FILE" "$ITER3_RESULTS" "$LIVETEST_DIR/env.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Python stdlib import smoke..."
.venv/bin/python -c "import json, pathlib, subprocess, re, datetime; print('OK')" || { echo "FAIL: stdlib import smoke" >&2; exit 1; }

echo "[1c/8] Tooling + acquire-primary CLI present..."
which argus-ctl orchestrator-ctl tmux > /dev/null || { echo "FAIL: missing argus-ctl/orchestrator-ctl/tmux" >&2; exit 1; }
argus-ctl acquire-primary --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl acquire-primary not installed" >&2; exit 1; }
echo "       acquire-primary CLI verified present"

echo "[1d/8] Livetest run scripts present..."
for n in 12 13 15 17 24 25 46; do
    [ -f "$LIVETEST_DIR/scenarios/tier-b/run/tier-b-${n}-run.sh" ] || { echo "FAIL: missing tier-b-${n}-run.sh" >&2; exit 1; }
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
echo "[6/8] Session: $SESSION_ID (sonnet)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-b-iter-4-test-infra-w1, a sonnet WORKER. Parent: pm-argus.

Mission: fix 5 livetest run-script bugs (F-iter3-2/-3/-5). ZERO argus code change. 6 files modified in /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-4-test-infra-worker-brief.md

Brief structure: §0 scope · §1 pre-flight (10 checks) · §2 Phase A captures · §3 Phase B 6 edits · §4 Phase C smoke · §5 Phase D commit · §6 §13 surface · §7 sealed disciplines · §8 timeline ~45-60min.

CRITICAL inputs:
  - CEO §13 STAMP iter-3 Option A: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md
  - Iter-3 results (F-iter3-2/-3/-5 detail): /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md
  - Reference patterns: tier-b-46-run.sh (acquire-primary chain) + tier-b-26-run.sh (admin-scope caller)
  - PluginManifest schema source: argus/plugins/manifest.py

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-b-iter-4-test-infra-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex; shape-only verification.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T16: verify FULL CONSUMPTION SEMANTICS of inline TOML/code BEFORE writing manifests (grep PluginManifest schema first).

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=5+): send `exit` send-keys to own pane after §13 STATUS_REPORT confirmed.

CRITICAL — PM commit -o flag pattern: git add <explicit paths> (NOT -A); commit only listed files. cd into livetest repo (/home/claude/Projects/argus-v2-livetest) for the run-script commit; return to argus repo for STATUS_REPORT.

CRITICAL — tier-b-12 may DEFER to F-iter3-4 break-glass-bootstrap-w1 worker if bootstrap mechanism not yet landed at Phase C time. If deferred, annotate script with `# DEFERRED: requires F-iter3-4 fix` + set Phase C verdict to PARTIAL.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §2 Phase A: capture acquire-primary chain (from tier-b-46) + PluginManifest schema (Python introspection) + admin-scope caller pattern (from tier-b-26)
5. Phase A state-doc + STATUS_REPORT
6. Brief §3 Phase B: 6 file edits (tier-b-12/13/15/17/24/25)
7. Phase B state-doc + STATUS_REPORT
8. Brief §4 Phase C: smoke each modified script + capture verdicts
9. Brief §5 Phase D: aggregate results doc + git commit (in livetest repo with -o flag)
10. §6 §13 STATUS_REPORT to pm-argus (file-pointer; ≤250 chars Hermes payload; L0-fallback as needed)
11. Worker exits cleanly post-§13

Banked workarounds:
- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback (#SEND-KEYS pm-argus ...; Read <comms-path>) — proven n=30+ this session

Quality > velocity. ETA ~45-60min per brief §8.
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
