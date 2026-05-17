#!/bin/bash
# Launch w3-mcp-server-worker (Argus Phase A.a1 W3 — Option α; sonnet worker).
# Single-day worker; 1 file (argus/daemon/mcp_server.py) per W3 brief.
#
# Wraps mcp.server.lowlevel.Server in Starlette+Uvicorn ASGI w/ X-Argus-Token
# auth middleware. Reads W1's concrete db code (sessions.token_hash) for
# token-validation lookups; X-Argus-Agent-Id bound from sessions.agent_id
# (registry-authoritative, header IGNORED).
#
# Parameterized from launch-w1-storage-token-worker.sh. All infrastructure
# preserved: sidecar dir, .mcp.json, .claude/settings.local.json, channels
# flag, hermes_hook config, --model sonnet flag, double-Enter dialog dismiss.
#
# Worker reports to tl-daemon-core via Hermes. PM-Argus spawns + executes;
# tl-daemon-core orchestrates post-spawn.
#
# Pre-launch dep-validation (banked from W1 aiosqlite stall — CEO direction):
# venv must have mcp + starlette + uvicorn importable BEFORE worker dispatch.
# This script verifies before token issuance to fail-fast on dep gaps.
#
# Usage: ./launch-w3-mcp-server-worker.sh

set -e

AGENT_ID="w3-mcp-server-worker"
ROLE="WORKER"
PARENT="tl-daemon-core"
WORKDIR="/tmp/w3-mcp-server-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md"
ARGUS_ROOT="/home/claude/Projects/kyle-projects/argus"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="

# 1. Pre-conditions
echo "[1/8] Checking pre-conditions..."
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

# 1a. Pre-flight venv dep-validation (banked from W1 aiosqlite stall)
echo "[1a/8] Verifying W3 deps in $ARGUS_ROOT/.venv..."
"$ARGUS_ROOT/.venv/bin/python" -c "from mcp.server.lowlevel import Server; from mcp.server.sse import SseServerTransport; from starlette.applications import Starlette; from starlette.routing import Route, Mount; from starlette.middleware.base import BaseHTTPMiddleware; import uvicorn; import aiosqlite" 2>&1 || {
    echo "FAIL: pre-flight imports failed. Install missing deps before launch:" >&2
    echo "  cd $ARGUS_ROOT && .venv/bin/pip install 'mcp>=1.27' 'starlette>=0.40' 'uvicorn>=0.30' aiosqlite" >&2
    exit 1
}
echo "       all imports clean (mcp lowlevel.Server + SseServerTransport + Starlette + middleware + uvicorn + aiosqlite)"

# 2. Issue fresh registration token (60s TTL)
echo "[2/8] Issuing registration token (parent=${PARENT})..."
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token issuance: $TOKEN_JSON" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}... (60s expiry)"

# 3. Prepare sidecar data dir
echo "[3/8] Preparing $SIDECAR_DATA_DIR..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

# 4. Write .mcp.json in worker working dir
echo "[4/8] Writing $WORKDIR/.mcp.json..."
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
echo "[5/8] Writing $WORKDIR/.claude/settings.local.json..."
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
echo "[6/8] Fresh session: $SESSION_ID"
cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are w3-mcp-server-worker, a single-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Daemon-Core to implement Argus Phase A.a1 MCP-over-HTTP server + X-Argus-Token middleware.

Your mission: 1 file — argus/daemon/mcp_server.py. Wraps `mcp.server.lowlevel.Server` (NOT FastMCP — sealed) in Starlette+Uvicorn ASGI. Per-request middleware validates X-Argus-Token header via sha256-compare against W1's sessions.token_hash; X-Argus-Agent-Id bound from sessions.agent_id (registry-authoritative; NEVER trusted from header).

**CRITICAL CONTEXT:** W1 (storage + token issuance + Database Protocol) and W2 (process supervisor) are COMPLETE — concrete code on disk. Your scope unblocks W4 (daemon entry + sd_notify). Your work satisfies Conductor Review A item 2 (lowlevel.Server NOT FastMCP + auth-reject path) + validation-middle of item 3 (env-var expansion end-to-end).

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md

The brief specifies: bootstrap order (brief + plan §phase-A lines 142-199 + interface sketch §Surface 2 + dispatch plan §W3 + W1's db code + W1's token_issuer + _interfaces.py + Phase A spike server + URL-path fallback memo) → bootstrap-ack STATUS_REPORT to tl-daemon-core BEFORE scope work → 1 file → completion STATUS_REPORT.

**Project venv:** `/home/claude/Projects/kyle-projects/argus/.venv` already has mcp 1.27.1 + starlette 1.0.0 + uvicorn 0.47.0 + aiosqlite 0.22.1 + pydantic 2.13.4 installed. Pre-flight import check passed at launch-script-time. pyright CLI uses this venv (pyproject.toml [tool.pyright] venvPath="." venv=".venv").

CRITICAL: route ALL reports to tl-daemon-core via Hermes (`mcp__hermes__send_message(target='tl-daemon-core', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, identity binding error, queue full), STOP and ESCALATE per brief §9 (2-4 options + recommendation).

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Single-day lifecycle: bootstrap → scope work → final completion. Two Hermes STATUS_REPORTs total (bootstrap-ack + completion).

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-daemon-core.
PROMPTEOF

# 7. Launch in tmux background window
# --model sonnet enforces cost doctrine: workers run on sonnet (TLs/PMs stay on default = Opus).
# --dangerously-load-development-channels server:hermes enables wake-pump v5 channel-notify.
echo "[7/8] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (default option 1 selected; Enter confirms).
# CRITICAL: this dialog blocks MCP server startup. Registration token has 60s
# TTL — dialog MUST be dismissed promptly or hermes-sidecar fails to register
# and exits. Double-tap (5s + 5s) handles both early-load and late-load timing.
# Banked 2026-05-17 from W1+W2 launches + TL kill+respawn (--resume also triggers).
echo "[7a] Dismissing channels-flag dialog (double Enter — redundant timing tap)..."
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

# 8. Verification — wait for sidecar startup + orchestrator registration
echo "[8/8] Waiting 15s, then verifying..."
sleep 15
echo ""
echo "=== orchestrator-ctl agent-list ==="
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:32s} {a['role']:8s} {a['status']:10s} parent={a.get('parent_id','-')}\") for a in d.get('agents', [])]"
echo ""
echo "=== launch complete ==="
echo "Agent ID:    $AGENT_ID"
echo "Parent:      $PARENT"
echo "Session ID:  $SESSION_ID"
echo "Working dir: $WORKDIR"
echo "Tmux window: $TMUX_SESSION:$TMUX_WINDOW"
echo "Brief:       $BRIEF_FILE"
echo "(No Aletheia key — single-day worker; brief + Hermes + git staging is the operational surface)"
