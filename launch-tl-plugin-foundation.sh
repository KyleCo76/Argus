#!/bin/bash
# Launch tl-plugin-foundation (sub-TL of conceptual TL-Plugin-Architecture parent).
# Adapted from launch-tl-daemon-core.sh — same structure; different identity.
#
# Sub-area ownership: Argus Phase A.a2 (plugin architecture protocol surface).
# Sister TL: tl-daemon-core (a1 sub-area). Interface convergence per
# `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md`.
#
# Cost-doctrine note: TLs stay on default model (Opus); NO --model flag here.
# Worker launch scripts under this TL pass --model sonnet for their workers.
#
# Usage:
#   ./launch-tl-plugin-foundation.sh           — fresh session-id (default for new TL)
#   ./launch-tl-plugin-foundation.sh --resume  — resume persisted session ID (post-pause)
#
# Pre-conditions (script checks each; fails fast if any miss):
#   - orchestrator-daemon active
#   - Aletheia key at ~/.aletheia/keys/tl-plugin-foundation.key (0600; entry_scope=pm-argus
#     per established Argus precedent; minted via PM-Argus's mcp__aletheia__create_key)
#   - TL working dir at argus/tl-plugin-foundation/ (PM-Argus creates manually pre-launch)
#   - Brief at argus/comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md
#   - No live tl-plugin-foundation sidecar process
#   - No existing tmux window named tl-plugin-foundation

set -e

AGENT_ID="tl-plugin-foundation"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/tl-plugin-foundation"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="

# 1. Pre-conditions
echo "[1/8] Checking pre-conditions..."
[ -d "$WORKDIR" ] || { echo "FAIL: working dir missing: $WORKDIR" >&2; exit 1; }
[ -f "$BRIEF_FILE" ] || { echo "FAIL: brief missing: $BRIEF_FILE" >&2; exit 1; }
[ -f "$KEY_FILE" ] || { echo "FAIL: Aletheia key missing: $KEY_FILE" >&2; exit 1; }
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

# 4. Write .mcp.json in TL working dir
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

# 5. Write .claude/settings.local.json in TL working dir — hermes_hook PreToolUse + PostToolUse
# Pattern adapted from aletheia-v2/.claude/settings.local.json; HERMES_DATA_DIR points at THIS TL's sidecar data dir
# (NOT a parent's). This is the wake-pump v5 mechanism — without this, the TL won't receive Hermes channel wakes.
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

# 6. Determine session ID
if [ "$1" = "--resume" ] && [ -f "$SESSION_FILE" ]; then
    SESSION_ID=$(cat "$SESSION_FILE")
    CLAUDE_ARG="--resume $SESSION_ID"
    echo "[6/8] Resuming session: $SESSION_ID"
elif [ "$1" = "--resume" ]; then
    echo "FAIL: --resume requested but no session file at $SESSION_FILE" >&2
    exit 1
else
    SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
    echo "$SESSION_ID" > "$SESSION_FILE"
    CLAUDE_ARG="--session-id $SESSION_ID"
    echo "[6/8] Fresh session: $SESSION_ID"
fi

# 7. Write initial prompt — short pointer; the TL reads the brief in full as step 1 of bootstrap
cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tl-plugin-foundation, a fresh TL session for Argus v1 build — owning Phase A sub-area `a2` (plugin architecture protocol surface). You are the sub-TL of the conceptual TL-Plugin-Architecture parent grouping; your scope is a2 only. Sister TL tl-daemon-core owns a1 (daemon foundation + identity model + spike) and is in-flight.

PM-Argus is your parent. CEO is your grandparent — do NOT message CEO or Kyle directly; route everything through PM-Argus. Cross-TL coordination with tl-daemon-core is permitted via Hermes (interface convergence on 3 surfaces from the a1-a2 interface sketch).

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md

The brief is your kickoff: identity, the orchestrate-only principle (CRITICAL — you do NOT write code; sonnet workers do via Option α PM-spawn / TL-orchestrate), bootstrap order including a1-a2 interface sketch reaction, Phase A.a2 scope, inviolable constraints (SDK-client-per-plugin aggregator pattern NOT shallow-byte-router; TOML+Pydantic v2; sealed lifecycle states; restart-with-exponential-backoff; stdio multiplexing safety; plugins NEVER have ambient authority; Strategy 1 doctrine cite-verbatim; sonnet workers via --model launch flag), Phase F crossover (DO NOT BUILD F; just establish protocol foundation it consumes), worker dispatch doctrine (copy-paste-verbatim block; PM-spawn/TL-orchestrate division), ack cadence including cross-TL coordination, Conductor Review A items 8-11 as your gate (items 1-7+12 belong to tl-daemon-core), operational guardrails, and state pointers.

After bootstrap, send a STATUS_REPORT to pm-argus confirming: bootstrap complete; key claimed; pane clean; sealed inputs absorbed without disagreement; INITIAL REACTION to the 9 open questions in the a1-a2 interface sketch (your starting position for joint TL convergence — flag which need joint discussion vs which you can answer immediately). Then stand by for first dispatch direction.

Comms: Hermes does NOT wake idle sessions. Every outbound message to pm-argus: `mcp__hermes__send_message(target='pm-argus', ...)` PLUS `tmux send-keys -t claude:pm-argus '#SEND-KEYS <pointer>' Enter`. L0 send-keys discipline applies until PM-Argus tells you L1 channel-notify is proven for your link. Same for cross-TL Hermes traffic with tl-daemon-core.
PROMPTEOF

# 8. Launch in tmux background window — channels flag is required for wake-pump v5 channel-notify
# (the `notifications/claude/channel` MCP extension Hermes uses to wake idle sessions).
# NO --model flag: TLs stay on default (Opus) per cost doctrine; only workers get --model sonnet.
echo "[7/8] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --dangerously-load-development-channels server:hermes $CLAUDE_ARG \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (default option 1 selected; Enter confirms).
# Mandatory double-tap pattern per `feedback_argus_worker_launch_dialog_dismiss.md`:
# fires for BOTH fresh launches AND --resume. Without this, the dialog blocks
# hermes-sidecar startup until the 60s registration token expires.
echo "[7a] Dismissing channels-flag dialog (double Enter — redundant timing tap)..."
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

# 9. Verification — wait for sidecar registration
echo "[8/8] Waiting 15s, then verifying..."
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
echo "Aletheia:    $KEY_FILE"
