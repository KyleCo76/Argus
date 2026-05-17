#!/bin/bash
# Launch manifest-schema-worker (Argus Phase A.a2 Surface A — Option α; sonnet worker).
# Multi-day worker; 3 deliverables (argus/plugin/__init__.py + argus/plugin/manifest.py
# + argus-plugin.toml reference) per Surface A brief.
#
# Adapted from launch-w1-storage-token-worker.sh — same structure + double-Enter
# dialog dismiss pattern per `feedback_argus_worker_launch_dialog_dismiss.md`.
#
# Worker reports to tl-plugin-foundation via Hermes (parent in registry hierarchy).
# PM-Argus spawns + executes; tl-plugin-foundation orchestrates post-spawn.
#
# Renamed from a2's proposed `w1-manifest-schema-worker` per PM authority — avoids
# collision with a1's `w1-storage-token-worker` in the flat global agent registry.
#
# Usage: ./launch-manifest-schema-worker.sh

set -e

AGENT_ID="manifest-schema-worker"
ROLE="WORKER"
PARENT="tl-plugin-foundation"
WORKDIR="/tmp/manifest-schema-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-a-manifest-schema-worker-brief.md"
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
You are manifest-schema-worker, a multi-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Plugin-Foundation (a2) to implement Argus Phase A.a2 Surface A — the plugin manifest schema.

Your mission: 3 deliverables — argus/plugin/__init__.py (minimal package skeleton) + argus/plugin/manifest.py (Pydantic v2 schema; PluginManifest + PluginInfo + Lifecycle + Dependencies + Permissions + 6 capability variants under a Discriminator('type') tagged union + load_manifest + dump_manifest with atomic write) + argus-plugin.toml (reference verification artifact at repo root, exercises ≥2 capability variants per Conductor Review A item 8).

**CRITICAL CONTEXT:** This is a2's foundation-of-foundations file. Every later a2 worker (Surface B control-plane, Surface C state-machine, Surface D supervisor, Surface E argus-ctl) consumes your manifest types. Reference TOML validation through your schema is Phase A acceptance gate CR-A item 8.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-a-manifest-schema-worker-brief.md

The brief specifies: bootstrap order (this brief + plan §phase-A lines 142-199 + argus/_interfaces.py a2 section + CR-A item 8 lines 217-218) → bootstrap-ack STATUS_REPORT to tl-plugin-foundation BEFORE writing code → 3 deliverables per §5 → completion STATUS_REPORT.

**pyproject.toml STATUS (PM update — your brief §5.4 escalation closed):** pyproject.toml exists at repo root with pydantic>=2.0 + tomli-w>=1.0 + aiosqlite>=0.20 declared. `.venv` at argus/.venv has all deps installed. [tool.pyright] in pyproject.toml has venvPath="." + venv=".venv" configured. DO NOT touch pyproject.toml — it's PM-managed coordination infrastructure.

CRITICAL: route ALL reports to tl-plugin-foundation via Hermes (`mcp__hermes__send_message(target='tl-plugin-foundation', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, identity binding error, queue full), STOP and ESCALATE per brief §9.

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

The single-line reference manifest verification (per brief §10): `python -c "from argus.plugin.manifest import load_manifest; print(load_manifest('argus-plugin.toml'))"` is acceptable — it's a single Python expression, NOT a pytest invocation.

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-plugin-foundation.
PROMPTEOF

# 7. Launch in tmux background window
# --model sonnet enforces cost doctrine: workers run on sonnet (TLs/PMs stay on default = Opus).
# --dangerously-load-development-channels server:hermes enables wake-pump v5 channel-notify.
echo "[7/7] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (default option 1 selected; Enter confirms).
# Mandatory double-tap pattern per `feedback_argus_worker_launch_dialog_dismiss.md`
# memory: handles both early-load and late-load CC startup timing variance; both
# Enters fire within the 60s registration token TTL.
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
