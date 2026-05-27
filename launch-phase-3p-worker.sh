#!/bin/bash
# Parameterized launcher for Argus V3 Phase 3-P (Argus-Hermes plugin) workers (sonnet).
# Parent: tl-hermes-plugin. One script, many workers — DRY across P-W1..P-W5.
# Self-generates the worker's workspace (CLAUDE.md + .claude/settings.local.json with
# claudeMdExcludes + per-agent HERMES_DATA_DIR hooks) + token-bearing .mcp.json, launches
# --model sonnet, dismisses dialogs, kicks off the prompt file.
#
# Usage:  ./launch-phase-3p-worker.sh <agent-id>
#   Requires: ~/.aletheia/keys/<agent-id>.key  AND  /tmp/<agent-id>-initial-prompt.txt
#
# SUBSTRATE NOTE (2026-05-27): live daemon has a RAM leak + sidecar reg-lapses; worker
# sidecar may register-fail ("Not registered") — EXPECTED. Worker uses L0 send-keys to
# claude:tl-hermes-plugin for reports. Do NOT re-register mid-session. Keep dispatch BOUNDED.
#
# Pre-conditions: orchestrator-daemon active; no live sidecar for <agent-id>; no tmux window <agent-id>.
set -e

AGENT_ID="${1:?usage: launch-phase-3p-worker.sh <agent-id>}"
ROLE="WORKER"
PARENT="tl-hermes-plugin"
REPO="/home/claude/Projects/kyle-projects/argus"
WORKDIR="$REPO/$AGENT_ID"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="

echo "[1/9] Pre-conditions..."
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE" >&2; exit 1; }
[ -f "$PROMPT_FILE" ] || { echo "FAIL: prompt file missing: $PROMPT_FILE" >&2; exit 1; }
pgrep -f "orchestrator-daemon" >/dev/null 2>&1 || { echo "FAIL: orchestrator-daemon not active" >&2; exit 1; }
if pgrep -f "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" >/dev/null 2>&1; then
    echo "FAIL: existing sidecar for ${AGENT_ID}; kill -9 it first" >&2
    pgrep -af "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" >&2; exit 1
fi
if tmux list-windows -a 2>/dev/null | grep -qE ":\s*${TMUX_WINDOW}(\s|\*|-|$)"; then
    echo "FAIL: tmux window '${TMUX_WINDOW}' already exists" >&2; exit 1
fi

echo "[2/9] Generate workspace ($WORKDIR)..."
mkdir -p "$WORKDIR/.claude"
cat > "$WORKDIR/CLAUDE.md" <<CLAUDEEOF
# ${AGENT_ID} — Argus V3 Phase 3-P (Argus-Hermes plugin) worker (sonnet)

You are a bounded one-shot implementation worker for the Artemis V3 build.
Parent: **tl-hermes-plugin**. You are **sonnet**. Your full task lives in your
spawn prompt (/tmp/${AGENT_ID}-initial-prompt.txt) — read it and follow it exactly.
Do NOT assume any TL/PM/CEO identity. This CLAUDE.md is intentionally minimal;
the spawn prompt is your only source of truth.
CLAUDEEOF
cat > "$WORKDIR/.claude/settings.local.json" <<SETTINGSEOF
{
  "claudeMdExcludes": [
    "/home/claude/Projects/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/tl-hermes-plugin/CLAUDE.md"
  ],
  "hooks": {
    "PreToolUse": [
      { "matcher": "", "hooks": [ { "type": "command", "command": "HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook pre_tool_use" } ] }
    ],
    "PostToolUse": [
      { "matcher": "", "hooks": [ { "type": "command", "command": "HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook post_tool_use" } ] }
    ]
  }
}
SETTINGSEOF

echo "[3/9] Mark prior DEAD + mint registration token..."
orchestrator-ctl agent-status "$AGENT_ID" DEAD >/dev/null 2>&1 || true
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token issuance: $TOKEN_JSON" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}... (60s expiry)"

echo "[4/9] Prepare $SIDECAR_DATA_DIR..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

echo "[5/9] Write $WORKDIR/.mcp.json (token-bearing)..."
cat > "$WORKDIR/.mcp.json" <<MCPEOF
{
  "mcpServers": {
    "hermes": {
      "command": "hermes-sidecar",
      "args": ["--agent-id", "$AGENT_ID", "--role", "$ROLE", "--mcp", "--data-dir", "$SIDECAR_DATA_DIR"],
      "env": {
        "HERMES_ADMIN_ENDPOINT": "ipc:///run/orchestrator/admin.ipc",
        "ORCHESTRATOR_REG_TOKEN": "$TOKEN"
      }
    }
  }
}
MCPEOF

echo "[6/9] Session id (fresh)..."
SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
echo "$SESSION_ID" > "$SESSION_FILE"; CLAUDE_ARG="--session-id $SESSION_ID"; echo "       fresh: $SESSION_ID"

echo "[7/9] Launch tmux window '$TMUX_WINDOW' (--model sonnet)..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes $CLAUDE_ARG"

echo "[8/9] Dismiss dialogs (triple Enter 5s+5s+5s)..."
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
echo "       boot settle (12s) + kick off..."
sleep 12
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" -l "You are ${AGENT_ID} (fresh sonnet session). Read ${PROMPT_FILE} and follow it exactly — it is your full bootstrap + task. Begin now."
sleep 1
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[9/9] Verify (15s)..."
sleep 15
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:28s} {a['role']:8s} {a['status']:8s} parent={a.get('parent_id','-')}\") for a in d.get('agents', []) if a['agent_id']=='${AGENT_ID}']" 2>/dev/null || echo "(agent-list parse skipped — sidecar reg may have lapsed; verify via capture-pane)"
echo "=== launch complete: $AGENT_ID (parent $PARENT, window $TMUX_SESSION:$TMUX_WINDOW, session $SESSION_ID) ==="
