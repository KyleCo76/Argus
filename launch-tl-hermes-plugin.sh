#!/bin/bash
# Launch tl-hermes-plugin (TL for the Argus-Hermes integration plugin, Artemis V3), Hermes-wrapped, tmux-paired.
# Parent: pm-artemis. Opus (TL reasons/orchestrates); its workers are sonnet, launched separately by TL-Hermes-Plugin.
# Adapted from launch-tl-argus.sh. Workspace files (CLAUDE.md, .claude/settings.local.json with claudeMdExcludes)
# are pre-written by pm-artemis; this script writes the token-bearing .mcp.json, launches, dismisses dialogs, kicks off.
#
# Pre-conditions: orchestrator-daemon active; ~/.aletheia/keys/tl-hermes-plugin.key present; no live tl-hermes-plugin sidecar; no tl-hermes-plugin tmux window.
set -e

AGENT_ID="tl-hermes-plugin"
ROLE="WORKER"               # orchestrator role enum: CEO|PM|WORKER|SENTINEL (TLs use WORKER; org-role TL is conceptual)
PARENT="pm-artemis"
REPO="/home/claude/Projects/kyle-projects/argus"
WORKDIR="$REPO/tl-hermes-plugin"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="

echo "[1/8] Pre-conditions..."
[ -d "$WORKDIR" ] || { echo "FAIL: workdir missing: $WORKDIR" >&2; exit 1; }
[ -f "$WORKDIR/CLAUDE.md" ] || { echo "FAIL: $WORKDIR/CLAUDE.md missing (pre-write it)" >&2; exit 1; }
[ -f "$WORKDIR/.claude/settings.local.json" ] || { echo "FAIL: settings.local.json missing" >&2; exit 1; }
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

echo "[2/8] Mark prior DEAD + mint registration token..."
orchestrator-ctl agent-status "$AGENT_ID" DEAD >/dev/null 2>&1 || true
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token issuance: $TOKEN_JSON" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}... (60s expiry — boot before it lapses)"

echo "[3/8] Prepare $SIDECAR_DATA_DIR..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

echo "[4/8] Write $WORKDIR/.mcp.json (token-bearing)..."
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

echo "[5/8] Session id (fresh first launch; --resume thereafter)..."
if [ "$1" = "--fresh" ] || [ ! -f "$SESSION_FILE" ]; then
    SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
    echo "$SESSION_ID" > "$SESSION_FILE"; CLAUDE_ARG="--session-id $SESSION_ID"; echo "       fresh: $SESSION_ID"
else
    SESSION_ID=$(cat "$SESSION_FILE"); CLAUDE_ARG="--resume $SESSION_ID"; echo "       resume: $SESSION_ID"
fi

echo "[6/8] Launch tmux window '$TMUX_WINDOW' (opus default)..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --dangerously-load-development-channels server:hermes $CLAUDE_ARG"

echo "[7/8] Dismiss dialogs (triple Enter 5s+5s+5s — channels-flag + settings TodoWrite-hook warning)..."
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[7a] Boot settle (12s) then kick off (pointer to prompt file)..."
sleep 12
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" -l "You are tl-hermes-plugin (fresh session). Read ${PROMPT_FILE} and follow it exactly — it is your full bootstrap + first job. Begin now."
sleep 1
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[8/8] Verify (15s)..."
sleep 15
echo "=== orchestrator-ctl agent-list (ACTIVE) ==="
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:24s} {a['role']:8s} {a['status']:8s} parent={a.get('parent_id','-')}\") for a in d.get('agents', []) if a['status']=='ACTIVE']" 2>/dev/null || echo "(agent-list parse skipped)"
echo "=== launch complete: $AGENT_ID (parent $PARENT, window $TMUX_SESSION:$TMUX_WINDOW, session $SESSION_ID) ==="
