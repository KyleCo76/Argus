#!/bin/bash
# Launch pyright-cleanup-worker (Option α first-validation test).
# Lightweight variant of launch-tl-daemon-core.sh for one-shot workers:
#   - NO Aletheia key (bounded one-shot, <10min, no persistent memory)
#   - Workdir under /tmp (ephemeral)
#   - All other infrastructure (sidecar dir, .mcp.json, .claude/settings.local.json,
#     channels flag, hermes_hook config) preserved per CEO direction.
#
# Per CEO sequential-validate doctrine (Option α first-validation test):
# this worker's mid-flight Hermes STATUS_REPORT to tl-daemon-core is the
# unambiguous proof point that unlocks the a2 TL spawn gate.
#
# Usage: ./launch-pyright-cleanup-worker.sh

set -e

AGENT_ID="pyright-cleanup-worker"
ROLE="WORKER"
PARENT="tl-daemon-core"
WORKDIR="/tmp/pyright-cleanup-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="

# 1. Pre-conditions
echo "[1/7] Checking pre-conditions..."
mkdir -p "$WORKDIR"
[ -f "$BRIEF_FILE" ] || { echo "FAIL: brief missing: $BRIEF_FILE" >&2; exit 1; }
pgrep -f "orchestrator-daemon" > /dev/null 2>&1 || { echo "FAIL: orchestrator-daemon not active" >&2; exit 1; }
if pgrep -f "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" > /dev/null 2>&1; then
    echo "FAIL: existing sidecar found for ${AGENT_ID}; kill it before re-launching" >&2
    pgrep -af "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" >&2
    exit 1
fi
if tmux list-windows -a 2>/dev/null | grep -qE ":\s*${TMUX_WINDOW}(\s|\*|-|$)"; then
    echo "FAIL: tmux window '${TMUX_WINDOW}' already exists" >&2
    exit 1
fi

# 2. Issue fresh registration token (60s TTL)
echo "[2/7] Issuing registration token (parent=${PARENT})..."
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token issuance: $TOKEN_JSON" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}... (60s expiry)"

# 3. Prepare sidecar data dir
echo "[3/7] Preparing $SIDECAR_DATA_DIR..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

# 4. Write .mcp.json in worker working dir
echo "[4/7] Writing $WORKDIR/.mcp.json..."
cat > "$WORKDIR/.mcp.json" <<MCPEOF
{
  "mcpServers": {
    "hermes": {
      "command": "hermes-sidecar",
      "args": [
        "--agent-id", "$AGENT_ID",
        "--role", "$ROLE",
        "--mcp",
        "--data-dir", "$SIDECAR_DATA_DIR"
      ],
      "env": {
        "HERMES_ADMIN_ENDPOINT": "ipc:///run/orchestrator/admin.ipc",
        "ORCHESTRATOR_REG_TOKEN": "$TOKEN"
      }
    }
  }
}
MCPEOF

# 5. Write .claude/settings.local.json in worker working dir — hermes_hook PreToolUse + PostToolUse
# Channels flag is required for wake-pump v5; hooks are required for hermes message draining.
echo "[5/7] Writing $WORKDIR/.claude/settings.local.json..."
mkdir -p "$WORKDIR/.claude"
cat > "$WORKDIR/.claude/settings.local.json" <<HOOKEOF
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook pre_tool_use"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook post_tool_use"
          }
        ]
      }
    ]
  }
}
HOOKEOF

# 6. Fresh session ID + initial prompt
SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
echo "$SESSION_ID" > "$SESSION_FILE"
echo "[6/7] Fresh session: $SESSION_ID"
cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are pyright-cleanup-worker, a one-shot sonnet worker spawned via Option α (mcp__hermes__spawn_agent) for the FIRST OPTION-α VALIDATION TEST per CEO direction.

Your mission: delete the unused `app` variable at /home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py line 167 (pyright diagnostic: "app" is not accessed). Trivial 1-line fix.

**WHY THIS DISPATCH MATTERS:** Your mid-flight Hermes STATUS_REPORT to tl-daemon-core is the routing-pattern proof point that unlocks the a2 TL spawn gate + authorizes substantive a1 daemon-build worker dispatches. Routing-pattern validity matters more than the fix itself.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md

The brief specifies: bootstrap → file read → bootstrap-ack STATUS_REPORT via mcp__hermes__send_message(target='tl-daemon-core', ...) BEFORE editing → apply fix → ruff + pyright pre-CI verification → completion STATUS_REPORT to tl-daemon-core → done.

CRITICAL: route ALL reports to tl-daemon-core via Hermes. Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, self-to-self rejection, identity binding error), STOP and use fallback channels per brief §2.

Pre-CI verification = `ruff check` + `pyright` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json.

Standing by once bootstrap complete and first mid-flight Hermes STATUS_REPORT sent to tl-daemon-core.
PROMPTEOF

# 7. Launch in tmux background window
# --model sonnet enforces cost doctrine: workers run on sonnet (TLs/PMs stay on default = Opus).
# Verified working via `claude --help` (--model flag) + live test 2026-05-17.
echo "[7/7] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 8. Verification
echo "Waiting 5s, then verifying..."
sleep 5
echo ""
echo "=== orchestrator-ctl agent-list ==="
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:30s} {a['role']:8s} {a['status']:10s} parent={a.get('parent_id','-')}\") for a in d.get('agents', [])]"
echo ""
echo "=== launch complete ==="
echo "Agent ID:    $AGENT_ID"
echo "Parent:      $PARENT"
echo "Session ID:  $SESSION_ID"
echo "Working dir: $WORKDIR"
echo "Tmux window: $TMUX_SESSION:$TMUX_WINDOW"
echo "Brief:       $BRIEF_FILE"
echo "(No Aletheia key — one-shot worker per CEO direction)"
