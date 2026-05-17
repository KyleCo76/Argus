#!/bin/bash
# Launch state-machine-worker (Argus Phase A.a2 Surface C — Option α; sonnet).
# Multi-day worker; 1 file (argus/plugin/state_machine.py ~400 LOC) per Surface
# C brief. Pure FSM logic + restart-backoff bookkeeping + audit-log writes.
#
# Adapted from launch-control-plane-worker.sh — same structure + double-Enter
# dialog dismiss pattern per `feedback_argus_worker_launch_dialog_dismiss.md`.
#
# Worker reports to tl-plugin-foundation via Hermes.
# PM-Argus spawns + executes; tl-plugin-foundation orchestrates post-spawn.
#
# Parallel with control-plane-worker dispatch per a2's authorized parallel-B+C
# request (CEO confirmed parallel-dispatch authority for a2 TL).
#
# No new deps — pure stdlib + Database Protocol consumed (already in .venv).
# a1 Protocols (ProcessHandle/ExitInfo dataclasses; ProcessSupervisor/Database
# Protocols) committed at SHA 35af525; brief §5.2 inline harness can construct
# ExitInfo+ProcessHandle directly without Mock.
#
# Usage: ./launch-state-machine-worker.sh

set -e

AGENT_ID="state-machine-worker"
ROLE="WORKER"
PARENT="tl-plugin-foundation"
WORKDIR="/tmp/state-machine-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-c-state-machine-worker-brief.md"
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
You are state-machine-worker, a multi-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Plugin-Foundation (a2) to implement Argus Phase A.a2 Surface C — the per-plugin lifecycle state machine.

Your mission: 1 file — argus/plugin/state_machine.py (~400 LOC) with PluginState enum (8 sealed states), StateMachine class implementing Surface B's LifecycleHandler Protocol, restart-backoff curve calculator, max-5/60s disabling rule, audit-log writes via Database.execute INSERT.

**CRITICAL CONTEXT:** Surface C is the per-plugin state tracker — source-of-truth for "is this plugin healthy enough to dispatch work to it?" Every downstream consumer (Phase F aggregator, Phase B hook injector, Phase H Workforce) calls `is_eligible_to_dispatch(plugin_id)`. Pure FSM logic + bookkeeping + audit writes — no networking; no spawning.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-c-state-machine-worker-brief.md

The brief specifies: bootstrap order (this brief + plan §phase-A lines 142-199 + argus/_interfaces.py for Database+ProcessSupervisor+ProcessHandle+ExitInfo+SPAWNING_TIMEOUT bounds + Surface B's LifecycleHandler Protocol from argus/plugin/control_plane.py + Surface A's manifest.py for STYLE REFERENCE + CR-A item 10 at line 220) → bootstrap-ack STATUS_REPORT to tl-plugin-foundation BEFORE writing code → 1 deliverable per §5.1 → inline async state-transition harness per §5.2 → completion STATUS_REPORT.

**a1 Protocols STATUS (PM update):** Commit 35af525 landed `argus/_interfaces.py` a1-section. `ProcessHandle` + `ExitInfo` are `@dataclass(frozen=True)` (matches W2's concrete implementation). Brief §5.2 inline harness can construct `ExitInfo(handle=ProcessHandle(...), exit_code=..., signal=..., runtime_seconds=..., last_stderr=b"")` DIRECTLY — no Mock or _StubExitInfo needed. The brief's contingent escalation note for Protocol-only encoding is INACTIVE.

**No new deps:** brief §5.3 confirmed (stdlib only; Database Protocol consumed). Pyproject.toml is PM-managed coordination infrastructure — DO NOT touch (brief §9 item 8 applies).

**Surface B (control-plane) NOTE:** control-plane-worker is running in parallel. Surface B's LifecycleHandler Protocol you implement is defined in `argus/plugin/control_plane.py` — if control-plane-worker hasn't yet committed that file when you read it, the Protocol may not yet exist on disk. ESCALATE per brief §9 if you hit "control_plane.LifecycleHandler unimportable" — tl-plugin-foundation will coordinate.

CRITICAL: route ALL reports to tl-plugin-foundation via Hermes (`mcp__hermes__send_message(target='tl-plugin-foundation', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode: connection refused, identity binding error, queue full), STOP and ESCALATE per brief §9.

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `.venv/bin/ruff check argus/` + `.venv/bin/pyright argus/` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Inline verification harness per brief §5.2: single `python -c` invocation (NOT a pytest run) verifying happy path (DISCOVERED→PENDING→SPAWNING→HEALTHY via on_register) + restart-backoff curve (5 rapid crashes within 60s observe FAILED_BACKOFF transitions with correct delay) + DISABLED-at-max (6th crash hits max-5/60s rule). Output captured for completion STATUS_REPORT. Harness file is NOT committed.

DO NOT invent states (8 sealed). DO NOT add transitions (12 sealed pairs). DO NOT mutate the backoff curve (sealed exact values: 1,2,4,8,16,32,64,128,256,300). DO NOT add audit event_type beyond the 4 sealed.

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
echo "(No new deps — uses stdlib only; Database Protocol from argus._interfaces consumed)"
