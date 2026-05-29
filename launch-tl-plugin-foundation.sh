#!/bin/bash
# Launch tl-plugin-foundation — Argus Phase F TL (Plugin Extension Points).
# RE-ENGAGEMENT post-Phase-A: same identity, key, workdir; new brief; fresh session
# (Phase A context recovered via Aletheia journal entries under agent_id=tl-plugin-foundation).
#
# Phase F scope: SDK-client-per-plugin aggregator + event pub/sub + middleware chain +
# tmux session ops + system-integration composition + hook-contribution aggregation.
# Plan reference: docs/plans/designs/argus-plan.md lines 645-715.
#
# Cost-doctrine note: TLs stay on default model (Opus); NO --model flag here.
# Worker launch scripts under this TL pass --model sonnet for their workers.
#
# Usage:
#   ./launch-tl-plugin-foundation.sh           — fresh session-id (default for re-engagement)
#   ./launch-tl-plugin-foundation.sh --resume  — resume persisted session ID (post-pause)
#
# Pre-conditions (script checks each; fails fast if any miss):
#   - orchestrator-daemon active
#   - Aletheia key at ~/.aletheia/keys/tl-plugin-foundation.key (0600; entry_scope=pm-argus
#     per established Argus precedent; preserved from Phase A — DO NOT re-mint)
#   - TL working dir at argus/tl-plugin-foundation/ (preserved from Phase A)
#   - Brief at argus/comms/2026-05-18-pm-argus-tl-plugin-foundation-phase-f-brief.md
#   - No live tl-plugin-foundation sidecar process
#   - No existing tmux window named tl-plugin-foundation

set -e

AGENT_ID="tl-plugin-foundation"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/tl-plugin-foundation"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-18-pm-argus-tl-plugin-foundation-phase-f-brief.md"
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
You are tl-plugin-foundation, RE-ENGAGING post-Phase-A to own Argus Phase F — Plugin Extension Points. Same identity, key, and workdir as your Phase A tenure; fresh conversation session (Phase A close-out context preserved in Aletheia journal under agent_id=tl-plugin-foundation; recover via mcp__aletheia__list_entries).

Phase A is COMPLETE (CEO §13 approved 2026-05-17 evening; 12/12 CR-A FULL). Your Phase A surfaces A (manifest schema) + B (control plane) + C (state machine) + D (supervisor) + E (argus-ctl) all shipped under your prior orchestration. Phase F builds on that foundation — the six plugin extension categories that make Argus an extensible platform rather than a fixed daemon.

PM-Argus is your parent. CEO is your grandparent — do NOT message CEO or Kyle directly; route everything through PM-Argus. (Unlike Phase B's TL-Sessions, F has no sealed direct-CEO exception.)

Sister TLs (sub-parallel; F does NOT block on them):
- tl-sessions owns Phase B (Hook Injection + State Observation + Claimed-Session Model). F outputs cross into B via HOOK_CONTRIBUTIONS_UPDATED control-plane RPC — coordinate event-key naming + entries[] shape with TL-Sessions BEFORE Category F worker dispatch.
- tl-bash-exec owns Phase C (Bash Exec Wrapper). C does NOT interact with F.

Phase E (Cross-Session Permissions) is NOT YET BUILT. F integrates with E's router-gate at the call-dispatch boundary — STUB the integration as a sealed Protocol in argus/_interfaces.py Phase F section; current impl returns True (open) until Phase E lands.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-18-pm-argus-tl-plugin-foundation-phase-f-brief.md

The brief is your kickoff: identity, the orchestrate-only principle (CRITICAL — you do NOT write code; sonnet workers do via Option α PM-spawn / TL-orchestrate), bootstrap order including Phase A context recovery via Aletheia, Phase F scope (4 source files + control-plane RPC enum additions + _interfaces.py Phase F section), inviolable constraints (SDK-client-per-plugin aggregator pattern NOT shallow-byte-router — CEO-approved Phase 2→3 sealed; plugins NEVER have ambient authority; stdio multiplexing safety; .claude/settings.json shared danger-file — F emits RPC intent, B is sole writer; Strategy 1 doctrine cite-verbatim; sonnet workers via --model launch flag; permission-bypass CI test mandatory), sub-TL strategy choice (§5; PM-Argus's lean is option (b) single-TL matching post-Phase-A institutional pattern), worker dispatch doctrine (copy-paste-verbatim block; PM-spawn/TL-orchestrate division), Conductor Review F as your gate (12 items at plan lines 727-738), cross-phase contract with TL-Sessions's Hook-Injector (currently in flight as b-w3-hook-injector-worker), operational guardrails, and state pointers.

After bootstrap, send a STATUS_REPORT to pm-argus confirming: bootstrap complete; key claimed; Phase A context recovered from Aletheia; sealed inputs absorbed without disagreement; INITIAL REACTION to sub-TL strategy choice (§5) + read on whether joint design memo with TL-Sessions on HOOK_CONTRIBUTIONS_UPDATED schema is needed before Category F worker dispatch. Then stand by for first dispatch direction.

Comms: pure-Hermes is preferred (Phase A institutional doctrine retired the L0 mandate for downstream TLs). Use `mcp__hermes__send_message(target='pm-argus', message_type='STATUS_REPORT', ...)`. L0 fallback only on queue-full (file-pointer pattern ≤300 chars single-line per banked discipline).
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
