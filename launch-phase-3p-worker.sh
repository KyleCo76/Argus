#!/bin/bash
# DAEMON-LESS launcher for Argus V3 Phase 3-P (Argus-Hermes plugin) workers (sonnet).
# Parent: tl-hermes-plugin. One script, many workers — DRY across P-W1..P-W5.
#
# V2 orchestrator-daemon is RETIRED FOR GOOD (Kyle/CEO 2026-05-27) — NO token mint,
# NO hermes sidecar, NO channel flag, NO hermes hooks. Comms = send-keys (L0) + Sentinel.
# Per comms/2026-05-27-pm-artemis-daemon-less-worker-launch-directive.md.
#
# Self-generates the worker workspace:
#   .claude/settings.json       -> {"permissions":{"defaultMode":"bypassPermissions"}}  (PRE-TRUST the dir,
#                                   deterministically skip the folder-trust dialog — pane-ready is the ONLY verify now)
#   .claude/settings.local.json -> claudeMdExcludes (CEO + pm-artemis + tl-hermes-plugin), NO hermes hooks
#   CLAUDE.md                   -> minimal (spawn prompt is the source of truth)
# Launches plain `claude --model sonnet --session-id <uuid>`, triple-Enter dialog-dismiss,
# kicks off the brief, then LAUNCH-VERIFY = PANE-READY (claude proc live + CC TUI present).
#
# Usage:  ./launch-phase-3p-worker.sh <agent-id>
#   Requires: ~/.aletheia/keys/<agent-id>.key  AND  /tmp/<agent-id>-initial-prompt.txt
#   (Aletheia is UNAFFECTED by the daemon retirement — workers still claim keys/memory/journal.)
set -e

AGENT_ID="${1:?usage: launch-phase-3p-worker.sh <agent-id>}"
PARENT="tl-hermes-plugin"
REPO="/home/claude/Projects/kyle-projects/argus"
WORKDIR="$REPO/$AGENT_ID"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch (DAEMON-LESS) ==="

echo "[1/7] Pre-conditions..."
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE" >&2; exit 1; }
[ -f "$PROMPT_FILE" ] || { echo "FAIL: prompt file missing: $PROMPT_FILE" >&2; exit 1; }
if tmux list-windows -a 2>/dev/null | grep -qE ":\s*${TMUX_WINDOW}(\s|\*|-|$)"; then
    echo "FAIL: tmux window '${TMUX_WINDOW}' already exists" >&2; exit 1
fi

echo "[2/7] Generate workspace ($WORKDIR) + PRE-TRUST..."
mkdir -p "$WORKDIR/.claude"
# PRE-TRUST: seed .claude/settings.json BEFORE CC opens the dir (crews-fix pattern 690a855) —
# deterministic skip of the "Do you trust this folder?" dialog. CRITICAL daemon-less: pane-ready
# is the only launch-verify, so the trust gate MUST be pre-cleared (no send-keys timing race).
printf '%s\n' '{"permissions": {"defaultMode": "bypassPermissions"}}' > "$WORKDIR/.claude/settings.json"
cat > "$WORKDIR/CLAUDE.md" <<CLAUDEEOF
# ${AGENT_ID} — Argus V3 Phase 3-P (Argus-Hermes plugin) worker (sonnet)

You are a bounded one-shot implementation worker for the Artemis V3 build.
Parent: **tl-hermes-plugin**. You are **sonnet**. Your full task lives in your
spawn prompt (/tmp/${AGENT_ID}-initial-prompt.txt) — read it and follow it exactly.
Do NOT assume any TL/PM/CEO identity. This CLAUDE.md is intentionally minimal;
the spawn prompt is your only source of truth. Comms = send-keys (L0); the V2
Hermes daemon is retired (no mcp__hermes this session).
CLAUDEEOF
cat > "$WORKDIR/.claude/settings.local.json" <<SETTINGSEOF
{
  "claudeMdExcludes": [
    "/home/claude/Projects/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/CLAUDE.md",
    "/home/claude/Projects/kyle-projects/argus/tl-hermes-plugin/CLAUDE.md"
  ]
}
SETTINGSEOF

echo "[3/7] Session id (fresh)..."
SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
echo "$SESSION_ID" > "$SESSION_FILE"; echo "       fresh: $SESSION_ID"

echo "[4/7] Launch tmux window '$TMUX_WINDOW' (plain claude --model sonnet, NO hermes/channel)..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --model sonnet --session-id $SESSION_ID"

echo "[5/7] Dismiss dialogs (triple Enter 5s+5s+5s)..."
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[6/7] Boot settle (12s) + kick off (pointer to brief)..."
sleep 12
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" -l "You are ${AGENT_ID} (fresh sonnet session). Read ${PROMPT_FILE} and follow it exactly — it is your full bootstrap + task. Begin now."
sleep 1
tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[7/7] LAUNCH-VERIFY = PANE-READY (15s settle)..."
sleep 15
CLAUDE_RUNNING=$(pgrep -fc "claude .*$SESSION_ID" 2>/dev/null || echo 0)
PANE_TXT=$(tmux capture-pane -p -t "${TMUX_SESSION}:${TMUX_WINDOW}" 2>/dev/null)
if [ "${CLAUDE_RUNNING:-0}" -ge 1 ] && echo "$PANE_TXT" | grep -qE "❯|ctx:|bypass permissions|Sonnet"; then
    echo "       PANE-READY: VERIFIED (claude proc live + CC TUI present)"
else
    echo "       PANE-READY: NOT CONFIRMED (claude_running=${CLAUDE_RUNNING}) — inspect capture-pane:" >&2
    echo "$PANE_TXT" | grep -vE '^[[:space:]]*$' | tail -12 >&2
fi
echo "=== launch complete: $AGENT_ID (parent $PARENT, window $TMUX_SESSION:$TMUX_WINDOW, session $SESSION_ID) ==="
