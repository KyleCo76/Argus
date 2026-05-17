#!/bin/bash
# Launch w1-storage-token-worker (Argus Phase A.a1 W1 — Option α; sonnet worker).
# Multi-day worker; 3 files (db/schema.py + migrations/0001_core_initial.sql +
# db/__init__.py + daemon/token_issuer.py) per W1 brief.
#
# Adapted from launch-pyright-cleanup-worker.sh (multi-day lifecycle, no
# --resume support yet; fresh session each invocation). All infrastructure
# preserved: sidecar dir, .mcp.json, .claude/settings.local.json, channels
# flag, hermes_hook config, --model sonnet flag.
#
# Worker reports to tl-daemon-core via Hermes (parent in registry hierarchy).
# PM-Argus spawns + executes; tl-daemon-core orchestrates post-spawn.
#
# Usage: ./launch-w1-storage-token-worker.sh

set -e

AGENT_ID="w1-storage-token-worker"
ROLE="WORKER"
PARENT="tl-daemon-core"
WORKDIR="/tmp/w1-storage-token-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w1-storage-token-worker-brief.md"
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
You are w1-storage-token-worker, a multi-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Daemon-Core to implement Argus Phase A.a1 storage layer + token issuance.

Your mission: 3 files — argus/db/schema.py + argus/db/migrations/0001_core_initial.sql + argus/db/__init__.py (Database class) + argus/daemon/token_issuer.py (mint + hash + tmpfile + .mcp.json generator).

**CRITICAL CONTEXT:** Your output unblocks W3 (mcp_server + middleware) the moment your schema is sealed (mid-flight Hermes STATUS_REPORT). The critical path runs W1 → W3 → W4; W2 (supervisor) runs in parallel with you.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w1-storage-token-worker-brief.md

The brief specifies: bootstrap order (brief + plan §phase-A lines 142-199 + interface sketch §Surface 2 + dispatch plan §W1 + URL-path fallback memo) → bootstrap-ack STATUS_REPORT to tl-daemon-core BEFORE scope work → 3 files → mid-flight "schema sealed" STATUS_REPORT (unblocks W3 dispatch downstream) → continue with token_issuer.py → completion STATUS_REPORT.

CRITICAL: route ALL reports to tl-daemon-core via Hermes (`mcp__hermes__send_message(target='tl-daemon-core', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, identity binding error, queue full), STOP and ESCALATE per brief §9 (2-4 options + recommendation).

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Multi-day lifecycle: bootstrap → schema work → "schema sealed" mid-flight → token issuance → final completion. Three Hermes STATUS_REPORTs total (bootstrap + schema sealed + completion).

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-daemon-core.
PROMPTEOF

# 7. Launch in tmux background window
# --model sonnet enforces cost doctrine: workers run on sonnet (TLs/PMs stay on default = Opus).
# --dangerously-load-development-channels server:hermes enables wake-pump v5 channel-notify.
echo "[7/7] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (default option 1 selected; Enter confirms).
# CRITICAL: this dialog blocks MCP server startup. Registration token has 60s TTL,
# so the dialog MUST be dismissed promptly or hermes-sidecar fails to register
# and exits. Observed bugs 2026-05-17 — first attempt died on token expiry; W1
# second attempt's 3s pre-Enter was too short (CC hadn't loaded dialog yet).
# Redundant double-tap pattern handles both early-load and late-load timing.
echo "[7a] Dismissing channels-flag dialog (double Enter — redundant timing tap)..."
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

# 8. Verification — wait long enough for sidecar startup + orchestrator registration
echo "Waiting 15s, then verifying..."
sleep 15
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
echo "(No Aletheia key — multi-day worker; brief + Hermes + git staging is the operational surface)"
