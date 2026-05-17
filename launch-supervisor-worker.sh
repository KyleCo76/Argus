#!/bin/bash
# Launch supervisor-worker (Argus Phase A.a2 Surface D — Option α; sonnet worker).
# Multi-day worker (~3-4 worker-days); 2+ files per brief:
#   - argus/plugin/supervisor.py (~500-650 LOC; PluginSupervisor wiring layer)
#   - argus/_reference_stub.py (~150-250 LOC; minimal stub plugin for CR-A 9+10 FULL)
#
# Surface D wires together Surfaces A (manifest) + B (control-plane) + C (state-machine)
# with a1's ProcessSupervisor (W2's argus/daemon/supervisor.py concrete; satisfies the
# ProcessSupervisor Protocol structurally). Wall-clock: ~3-4 worker-days; largest a2 scope.
# Worker satisfies CR-A items 9 + 10 FULL via subprocess verification of stub plugin.
#
# Parameterized from launch-w3-mcp-server-worker.sh. All infrastructure preserved:
# sidecar dir, .mcp.json, .claude/settings.local.json, channels flag, hermes_hook config,
# --model sonnet flag, double-Enter dialog dismiss, pre-flight venv import check.
#
# Worker reports to tl-plugin-foundation via Hermes. PM-Argus spawns + executes;
# tl-plugin-foundation orchestrates post-spawn.
#
# Usage: ./launch-supervisor-worker.sh

set -e

AGENT_ID="supervisor-worker"
ROLE="WORKER"
PARENT="tl-plugin-foundation"
WORKDIR="/tmp/supervisor-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-d-supervisor-worker-brief.md"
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

# 1a. Pre-flight venv dep-validation (banked from W1 aiosqlite stall — institutional pattern)
echo "[1a/8] Verifying Surface D deps in $ARGUS_ROOT/.venv..."
"$ARGUS_ROOT/.venv/bin/python" -c "
import asyncio, os, signal
import zmq, aiosqlite, pydantic
from argus._interfaces import ProcessSupervisor, Database, ARGUS_CONTROL_SOCK_PATH_TEMPLATE
from argus.plugin.manifest import load_manifest, PluginManifest
from argus.plugin.control_plane import ControlPlaneServer, LifecycleHandler
from argus.plugin.state_machine import StateMachine, PluginState
" 2>&1 || {
    echo "FAIL: pre-flight imports failed. Investigate dep gap before launch." >&2
    exit 1
}
echo "       all imports clean (Argus a2 surfaces A/B/C + _interfaces + zmq + aiosqlite + pydantic)"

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
You are supervisor-worker, a multi-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Plugin-Foundation to implement Argus Phase A.a2 Surface D — the plugin supervisor + minimal reference stub plugin (wiring layer that turns a2's manifest + control-plane + state-machine into a working plugin platform).

Your mission: 2 files —
- argus/plugin/supervisor.py (~500-650 LOC): PluginSupervisor class wiring Surfaces A/B/C with a1's ProcessSupervisor (W2's argus/daemon/supervisor.py concrete satisfies the ProcessSupervisor Protocol structurally). Discovery + topo-sorted spawn + control-plane wiring + restart-after-backoff (consumes state_machine's restart_eligible decision) + graceful drain.
- argus/_reference_stub.py (~150-250 LOC): minimal stub plugin used by your inline subprocess verification harness to satisfy CR-A items 9 + 10 FULL.

**CRITICAL CONTEXT:** Surfaces A (manifest) + B (control-plane) + C (state-machine) are COMPLETE — concrete code on disk under `argus/plugin/`. W2's a1 process supervisor is also on disk at `argus/daemon/supervisor.py`. Your scope is the wiring layer; NO new Protocols, NO field additions. If something seems missing, ESCALATE — don't invent.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-d-supervisor-worker-brief.md

The brief specifies: bootstrap order (brief + plan §phase-A 142-199 + _interfaces.py + Surfaces A/B/C files + CR-A items 9+10 verification approach) → bootstrap-ack STATUS_REPORT to tl-plugin-foundation BEFORE scope work → multi-day scope → mid-flight STATUS_REPORTs at meaningful checkpoints (TL-defined) → completion STATUS_REPORT.

**Project venv:** `/home/claude/Projects/kyle-projects/argus/.venv` has all Surface D deps installed (zmq + aiosqlite + pydantic + the existing argus.plugin modules). Pre-flight import check passed at launch-script-time. pyright CLI uses this venv (pyproject.toml [tool.pyright] venvPath="." venv=".venv").

CRITICAL: route ALL reports to tl-plugin-foundation via Hermes (`mcp__hermes__send_message(target='tl-plugin-foundation', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode), STOP and ESCALATE per brief's escalation section (2-4 options + recommendation).

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Multi-day lifecycle (3-4 days expected): bootstrap → discovery+topo-sort+spawn → restart-after-backoff → drain → reference stub + subprocess verification harness → final completion. Mid-flight escalation on non-trivial findings (scope-drift, unexpected interface gaps, subprocess-verification quirks) is REQUIRED.

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-plugin-foundation.
PROMPTEOF

# 7. Launch in tmux background window
# --model sonnet enforces cost doctrine: workers run on sonnet (TLs/PMs stay on default = Opus).
# --dangerously-load-development-channels server:hermes enables wake-pump v5 channel-notify.
echo "[7/8] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (default option 1 selected; Enter confirms).
# Double-tap (5s + 5s) handles both early-load and late-load timing.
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
echo "(No Aletheia key — multi-day worker; brief + Hermes + git staging is the operational surface)"
