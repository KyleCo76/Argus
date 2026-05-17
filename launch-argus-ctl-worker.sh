#!/bin/bash
# Launch argus-ctl-worker (Argus Phase A.a2 Surface E — Option α; sonnet worker).
# Single-day worker; 4 files per Surface E brief:
#   - argus/ctl/__init__.py (~40 LOC; main dispatcher + subcommand auto-discovery Protocol)
#   - argus/ctl/__main__.py (~3 LOC; python -m argus.ctl entry)
#   - argus/ctl/upgrade_plugin.py (~60-80 LOC; upgrade-plugin subcommand + atomic file lifecycle)
#   - argus/ctl/rollback_plugin.py (~50-70 LOC; rollback-plugin subcommand)
#
# Final a2 worker. Closes CR-A item 11 to FULL PASS via in-process verification
# harness (mirrors Surface D Option B stub ProcessSupervisor pattern). Total
# estimate: 150-200 LOC; ~1-1.5 worker-days.
#
# pyproject.toml [project.scripts] argus-ctl entry added by PM PROACTIVELY pre-launch.
# Worker will see it on bootstrap; no escalation cycle needed.
#
# Parameterized from launch-w4-server-systemd-notify-worker.sh. All infrastructure
# preserved: sidecar dir, .mcp.json, .claude/settings.local.json, channels flag,
# hermes_hook config, --model sonnet flag, double-Enter dialog dismiss, pre-flight
# venv imports.
#
# Worker reports to tl-plugin-foundation via Hermes. PM-Argus spawns + executes;
# tl-plugin-foundation orchestrates post-spawn.
#
# Usage: ./launch-argus-ctl-worker.sh

set -e

AGENT_ID="argus-ctl-worker"
ROLE="WORKER"
PARENT="tl-plugin-foundation"
WORKDIR="/tmp/argus-ctl-worker"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-e-argus-ctl-worker-brief.md"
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

# 1a. Pre-flight venv dep-validation (banked institutional pattern).
# Surface E uses stdlib argparse (no new dep) + existing argus.plugin.* modules.
echo "[1a/8] Verifying Surface E deps in $ARGUS_ROOT/.venv..."
"$ARGUS_ROOT/.venv/bin/python" -c "
import argparse, importlib, pkgutil, sys
from typing import Protocol
from argus.plugin.manifest import PluginManifest, load_manifest, dump_manifest
from argus.plugin.state_machine import StateMachine, PluginState
from argus.plugin.supervisor import PluginSupervisor
from argus._interfaces import Database, ProcessSupervisor
" 2>&1 || {
    echo "FAIL: pre-flight imports failed. Investigate dep gap before launch." >&2
    exit 1
}
echo "       all imports clean (stdlib argparse + argus.plugin.{manifest,state_machine,supervisor} + _interfaces)"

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

# 5. Write .claude/settings.local.json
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
You are argus-ctl-worker, a single-day sonnet worker spawned via Option α (mcp__hermes__spawn_agent) under TL-Plugin-Foundation to implement Argus Phase A.a2 Surface E — the FINAL a2 worker. Your scope is the operator-facing admin CLI for plugin upgrade-with-rollback.

Your mission: 4 files in argus/ctl/ —
- argus/ctl/__init__.py (~40 LOC): main dispatcher with subcommand auto-discovery (pkgutil + register/run Protocol pattern).
- argus/ctl/__main__.py (~3 LOC): `python -m argus.ctl` entry.
- argus/ctl/upgrade_plugin.py (~60-80 LOC): upgrade-plugin subcommand; atomic file lifecycle (.argus-plugin.toml.backup); auto-rollback on verify failure; sealed exit codes.
- argus/ctl/rollback_plugin.py (~50-70 LOC): rollback-plugin subcommand; restores from .backup; preserves preupgrade state for forensics.

**CRITICAL CONTEXT:** Surfaces A (manifest) + B (control-plane) + C (state-machine) + D (supervisor) are ALL COMPLETED + COMMITTED. Your scope consumes Surface A's load_manifest + dump_manifest + Surface D's PluginSupervisor.{restart_plugin, get_state, start_plugin, stop_plugin}. NO new Protocols. NO field additions. If something seems missing, ESCALATE.

Read your brief in full to begin bootstrap:

  /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-plugin-foundation-surface-e-argus-ctl-worker-brief.md

The brief specifies: bootstrap order (brief + plan §phase-A 142-199 + §6.E + Surface A/D files + _interfaces.py + CR-A item 11) → bootstrap-ack STATUS_REPORT to tl-plugin-foundation BEFORE scope work → 4 files + verification harness → completion STATUS_REPORT.

**Project venv:** `/home/claude/Projects/kyle-projects/argus/.venv` has all Surface E deps installed (stdlib argparse + already-imported argus.plugin.* modules). Pre-flight import check passed at launch-script-time. pyright CLI uses this venv (pyproject.toml [tool.pyright] venvPath="." venv=".venv"). **pyproject.toml [project.scripts] argus-ctl = "argus.ctl:main" ALREADY ADDED by PM** — no escalation needed for this config; pip install -e . deferred to post-commit (PM will run after Surface E commit lands).

**Verification harness pattern (CR-A item 11):** Single `python -c` invocation; in-process Option B stub ProcessSupervisor mirroring Surface D's verification approach. CRIB Surface D's _StubProcessSupervisor pattern from argus/plugin/supervisor.py if useful. NOT pytest. Strategy 1 inviolable.

CRITICAL: route ALL reports to tl-plugin-foundation via Hermes (`mcp__hermes__send_message(target='tl-plugin-foundation', message_type='STATUS_REPORT', payload='...')`). Do NOT message pm-argus, ceo-1, or Kyle directly. If Hermes routing fails (any mode), STOP and ESCALATE per brief §9 (2-4 options + recommendation).

If `mcp__hermes__send_message` is not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

Pre-CI verification = `ruff check` + `pyright` (CLI, NOT LSP) + `git diff --cached --stat` only. NO pytest of any kind. NO commits or pushes. NO modifications to user-global .claude/settings.json or pyproject.toml. Use absolute paths to the argus project root (/home/claude/Projects/kyle-projects/argus); your cwd may differ.

Single-day lifecycle: bootstrap → 4 files + verification harness → planned mid-flight checkpoint ("dispatcher + subcommands complete; beginning harness") → completion. ~3 STATUS_REPORTs total (bootstrap-ack + planned mid-flight + completion).

Standing by once bootstrap complete and first Hermes STATUS_REPORT sent to tl-plugin-foundation.
PROMPTEOF

# 7. Launch in tmux background window
echo "[7/8] Creating tmux window '$TMUX_WINDOW' and launching Claude..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --dangerously-load-development-channels server:hermes --session-id $SESSION_ID \"\$(cat $PROMPT_FILE)\""

# 7a. Dismiss channels-flag dialog (double-tap).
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
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:32s} {a['role']:8s} {a['status']:10s} parent={a.get('parent_id','-')}\") for a in d.get('agents', []) if a['status']=='ACTIVE']"
echo ""
echo "=== launch complete ==="
echo "Agent ID:    $AGENT_ID"
echo "Parent:      $PARENT"
echo "Session ID:  $SESSION_ID"
echo "Working dir: $WORKDIR"
echo "Tmux window: $TMUX_SESSION:$TMUX_WINDOW"
echo "Brief:       $BRIEF_FILE"
