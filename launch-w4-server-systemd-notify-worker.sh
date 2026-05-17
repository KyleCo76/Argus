#!/bin/bash
# Launch w4-server-systemd-notify-worker (Argus Phase A.a1 W4 — Option α; sonnet worker).
# Single-day worker; 2 files per W4 brief:
#   - argus/daemon/systemd_notify.py (~30-50 LOC; sd_notify(state) helper)
#   - argus/daemon/server.py (~150-250 LOC; daemon entry; wires W1+W2+W3 + uvicorn)
#
# Final a1 worker. Closes Conductor Review A items 1 + 3 + 5 to FULL PASS via
# integration (db + supervisor + mcp_server composed at daemon startup with
# Starlette lifespan handler firing sd_notify("READY=1") AFTER http+sqlite ready).
# TCP-localhost (127.0.0.1) bind INVIOLABLE.
#
# Parameterized from launch-w3-mcp-server-worker.sh. All infrastructure preserved:
# sidecar dir, .mcp.json, .claude/settings.local.json, channels flag, hermes_hook
# config, --model sonnet flag, double-Enter dialog dismiss, pre-flight venv imports.
#
# Worker reports to tl-daemon-core via Hermes. PM-Argus spawns + executes;
# tl-daemon-core orchestrates post-spawn.
#
# Usage: ./launch-w4-server-systemd-notify-worker.sh

set -e

AGENT_ID="w4-server-systemd-notify-worker"
ROLE="WORKER"
PARENT="tl-daemon-core"
WORKDIR="/tmp/w4-server-systemd-notify-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w4-server-systemd-notify-worker-brief.md"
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

# 1a. Pre-flight venv dep-validation (banked institutional pattern;
# feedback_argus_worker_launch_preflight_imports.md). For W4 specifically verifies
# the integration imports: stdlib socket + asyncio + Starlette lifespan + uvicorn
# + W1+W2+W3 argus modules + aiosqlite.
echo "[1a/8] Verifying W4 deps in $ARGUS_ROOT/.venv..."
"$ARGUS_ROOT/.venv/bin/python" -c "
import asyncio, socket, os
from contextlib import asynccontextmanager
from starlette.applications import Starlette
import uvicorn
import aiosqlite
from argus.db import get_db
from argus.daemon.supervisor import ProcessSupervisor
from argus.daemon.mcp_server import create_mcp_server
from argus._interfaces import Database, ProcessSupervisor as ProcessSupervisorProto
" 2>&1 || {
    echo "FAIL: pre-flight imports failed. Investigate dep gap before launch." >&2
    exit 1
}
echo "       all imports clean (stdlib + Starlette/uvicorn + W1 db.get_db + W2 supervisor + W3 mcp_server + _interfaces)"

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

# 5. Write .claude/settings.local.json in worker working dir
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
You are w4-server-systemd-notify-worker, a single-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Daemon-Core to implement Argus Phase A.a1 daemon-entry + systemd_notify — the FINAL a1 worker.

Your mission: 2 files —
- argus/daemon/systemd_notify.py (~30-50 LOC): sd_notify(state) helper; reads NOTIFY_SOCKET env-var; SOCK_DGRAM write; no-op outside systemd.
- argus/daemon/server.py (~150-250 LOC): daemon entry; wires W1 (get_db) + W2 (ProcessSupervisor) + W3 (create_mcp_server) + uvicorn into a runnable systemd Type=notify service; Starlette lifespan handler fires sd_notify("READY=1") AFTER http+sqlite ready; TCP-localhost (127.0.0.1) bind INVIOLABLE.

**CRITICAL CONTEXT:** W1 + W2 + W3 are COMPLETED + COMMITTED (9a6c7bd a1/storage-token + previous commit a1/supervisor + 15107eb a1/mcp-server). Your scope is integration — compose their outputs into a runnable daemon. Your completion closes Conductor Review A items 1 + 3 + 5 to FULL PASS via end-to-end runtime path.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-w4-server-systemd-notify-worker-brief.md

The brief specifies: bootstrap order (brief + plan §phase-A 142-199 + CR-A 201-236 + dispatch plan §W4 + W1 db code + W2 supervisor.py + W3 mcp_server.py + _interfaces.py + sd_notify ref + url-path memo) → bootstrap-ack STATUS_REPORT to tl-daemon-core BEFORE scope work → 2 files → completion STATUS_REPORT. Single-day lifecycle; 2 STATUS_REPORTs total.

**Project venv:** `/home/claude/Projects/kyle-projects/argus/.venv` has all W4 deps installed. Pre-flight import check passed at launch-script-time (W1 db.get_db + W2 ProcessSupervisor + W3 create_mcp_server + stdlib socket/asyncio + Starlette lifespan + uvicorn + aiosqlite all resolve cleanly). pyright CLI uses this venv.

CRITICAL: route ALL reports to tl-daemon-core via Hermes (`mcp__hermes__send_message(target='tl-daemon-core', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode), STOP and ESCALATE per brief §9 (2-4 options + recommendation).

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Inviolables: TCP-localhost (127.0.0.1) bind; sd_notify("READY=1") AFTER http+sqlite ready; sd_notify outside systemd = no-op; do NOT reimplement W1/W2/W3 (compose existing modules); if you find an upstream gap, STATUS_REPORT before adding W4 code that belongs upstream.

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-daemon-core.
PROMPTEOF

# 7. Launch in tmux background window
echo "[7/8] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (double-tap pattern).
echo "[7a] Dismissing channels-flag dialog (double Enter — redundant timing tap)..."
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

# 8. Verification — wait for sidecar startup + orchestrator registration
echo "[8/8] Waiting 15s, then verifying..."
sleep 15
echo ""
echo "=== orchestrator-ctl agent-list (ACTIVE only) ==="
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:36s} {a['role']:8s} {a['status']:10s} parent={a.get('parent_id','-')}\") for a in d.get('agents', []) if a['status']=='ACTIVE']"
echo ""
echo "=== launch complete ==="
echo "Agent ID:    $AGENT_ID"
echo "Parent:      $PARENT"
echo "Session ID:  $SESSION_ID"
echo "Working dir: $WORKDIR"
echo "Tmux window: $TMUX_SESSION:$TMUX_WINDOW"
echo "Brief:       $BRIEF_FILE"
