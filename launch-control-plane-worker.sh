#!/bin/bash
# Launch control-plane-worker (Argus Phase A.a2 Surface B — Option α; sonnet worker).
# Multi-day worker; 2 files (argus/plugin/control_plane_messages.py +
# argus/plugin/control_plane.py) per Surface B brief.
#
# Adapted from launch-manifest-schema-worker.sh — same structure + double-Enter
# dialog dismiss pattern per `feedback_argus_worker_launch_dialog_dismiss.md`.
#
# Worker reports to tl-plugin-foundation via Hermes (parent in registry hierarchy).
# PM-Argus spawns + executes; tl-plugin-foundation orchestrates post-spawn.
#
# pyzmq dep coordination CLOSED: pyzmq 27.1.0 + libzmq 4.3.5 pre-installed in
# argus/.venv by PM-Argus (per brief §5.4 resolution); worker §5.4 escalation
# path is INACTIVE on launch.
#
# Usage: ./launch-control-plane-worker.sh

set -e

AGENT_ID="control-plane-worker"
ROLE="WORKER"
PARENT="tl-plugin-foundation"
WORKDIR="/tmp/control-plane-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-b-control-plane-worker-brief.md"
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

# 5. Write .claude/settings.local.json in worker working dir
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
You are control-plane-worker, a multi-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Plugin-Foundation (a2) to implement Argus Phase A.a2 Surface B — the plugin control-plane RPC server.

Your mission: 2 files — argus/plugin/control_plane_messages.py (12 sealed Pydantic v2 message variants + 2 Discriminator unions) + argus/plugin/control_plane.py (ControlPlaneServer over ZMQ-asyncio ROUTER + LifecycleHandler Protocol + dispatch loop + correlation_id/Future pending-reply tracking).

**CRITICAL CONTEXT:** This is the WIRE PROTOCOL FOUNDATION for the Argus-plugin control plane. Every plugin sub-process talks to the Argus daemon over per-plugin UDS using JSON-framed messages defined here. Phase F's aggregator, Phase B's hook injector, and Phase H's Workforce all consume this protocol.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-b-control-plane-worker-brief.md

The brief specifies: bootstrap order (this brief + plan §phase-A lines 142-199 + argus/_interfaces.py for ARGUS_CONTROL_SOCK_PATH_TEMPLATE + Surface A's manifest.py for STYLE REFERENCE ONLY + CR-A item 9 at line 219) → bootstrap-ack STATUS_REPORT to tl-plugin-foundation BEFORE writing code → 2 deliverables per §5 → inline async DEALER-to-ROUTER round-trip verification per §5.3 → completion STATUS_REPORT.

**pyzmq STATUS (PM update — your brief §5.4 escalation is CLOSED):** pyzmq 27.1.0 + libzmq 4.3.5 pre-installed in `argus/.venv`. `zmq.asyncio` verified working. DO NOT escalate on pyzmq — it's resolved. DO NOT touch pyproject.toml — it's PM-managed coordination infrastructure (brief §9 item 8 still applies; only pyzmq line was added by PM-Argus). Brief §9 item 1 (pyzmq coordination) is now INACTIVE.

CRITICAL: route ALL reports to tl-plugin-foundation via Hermes (`mcp__hermes__send_message(target='tl-plugin-foundation', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, identity binding error, queue full), STOP and ESCALATE per brief §9.

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `.venv/bin/ruff check argus/` + `.venv/bin/pyright argus/` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Inline verification harness per brief §5.3: single `python -c` invocation (NOT a pytest run) verifying REGISTER + HEALTH_CHECK + DRAIN + SHUTDOWN round-trips. Output captured for completion STATUS_REPORT. Harness file is NOT committed.

DO NOT enumerate sub-message details beyond brief §5.1's field tables. DO NOT invent socket patterns other than ROUTER on server side. The 12 sealed message types + Discriminator unions are the entire schema — Phase F extends per-variant later.

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-plugin-foundation.
PROMPTEOF

# 7. Launch in tmux background window
echo "[7/7] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (double Enter — mandatory per institutional finding).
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
echo "(pyzmq 27.1.0 + libzmq 4.3.5 pre-installed in argus/.venv)"
