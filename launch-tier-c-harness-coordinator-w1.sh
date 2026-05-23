#!/bin/bash
# Launch tier-c-harness-coordinator-w1 — Tier C Wave-2 §2.1.2 coordinator
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: implementation (sonnet 4.6, 200k ctx); ~30-45min wall-clock.
# Depends on: §2.1.1 spawn-primitive LANDED (livetest-multi-spawn.sh executable).

set -e

AGENT_ID="tier-c-harness-coordinator-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="${WORKDIR}/brief.md"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight check (file existence)..."
for src in \
    "$BRIEF_FILE" \
    "/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh" \
    "/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh" \
    "/home/claude/Projects/argus-v2-livetest/env.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src (Wave 2 depends on §2.1.1 LANDED)" >&2; exit 1; }
done
[ -x "/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh" ] || { echo "FAIL: livetest-multi-spawn.sh not executable" >&2; exit 1; }

echo "[1b/8] Required binaries (python3, orchestrator-ctl)..."
command -v python3 >/dev/null || { echo "FAIL: python3 missing" >&2; exit 1; }
command -v orchestrator-ctl >/dev/null || { echo "FAIL: orchestrator-ctl missing" >&2; exit 1; }

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE" >&2; exit 1; }
pgrep -f "orchestrator-daemon" > /dev/null || { echo "FAIL: daemon down" >&2; exit 1; }
pgrep -f "/home/claude/.local/bin/hermes-sidecar --agent-id ${AGENT_ID}\b" > /dev/null && { echo "FAIL: existing sidecar" >&2; exit 1; }
tmux list-windows -a 2>/dev/null | grep -qE ":\s*${TMUX_WINDOW}(\s|\*|-|$)" && { echo "FAIL: window exists" >&2; exit 1; }

echo "[2/8] Token..."
TOKEN_JSON=$(orchestrator-ctl spawn "$AGENT_ID" "$ROLE" --parent-id "$PARENT")
TOKEN=$(echo "$TOKEN_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
[ -z "$TOKEN" ] && { echo "FAIL: token" >&2; exit 1; }
echo "       token: ${TOKEN:0:8}..."

echo "[3/8] Sidecar data dir..."
sudo mkdir -p "$SIDECAR_DATA_DIR" 2>/dev/null || mkdir -p "$SIDECAR_DATA_DIR"
sudo chown claude:claude "$SIDECAR_DATA_DIR" 2>/dev/null || true
rm -f "$SIDECAR_DATA_DIR/sidecar.sock" "$SIDECAR_DATA_DIR/sidecar.pid" 2>/dev/null || true

cat > "$WORKDIR/.mcp.json" <<MCPEOF
{"mcpServers":{"hermes":{"command":"hermes-sidecar","args":["--agent-id","$AGENT_ID","--role","$ROLE","--mcp","--data-dir","$SIDECAR_DATA_DIR"],"env":{"HERMES_ADMIN_ENDPOINT":"ipc:///run/orchestrator/admin.ipc","ORCHESTRATOR_REG_TOKEN":"$TOKEN"}}}}
MCPEOF

mkdir -p "$WORKDIR/.claude"
cat > "$WORKDIR/.claude/settings.local.json" <<HOOKEOF
{"hooks":{"PreToolUse":[{"matcher":"","hooks":[{"type":"command","command":"HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook pre_tool_use"}]}],"PostToolUse":[{"matcher":"","hooks":[{"type":"command","command":"HERMES_DATA_DIR=${SIDECAR_DATA_DIR} /home/claude/.local/share/pipx/venvs/orchestrator/bin/python -m orchestrator.hooks.hermes_hook post_tool_use"}]}]}}
HOOKEOF

SESSION_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
echo "$SESSION_ID" > "$SESSION_FILE"
echo "[6/8] Session: $SESSION_ID (sonnet)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-c-harness-coordinator-w1, a sonnet implementation worker. Parent: pm-argus.

Tier C Wave-2 §2.1.2: AUTHOR /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py — Python orchestration helper that fans-out spawn via §2.1.1 primitive, polls status, provides teardown. CONSUMES §2.1.1's stdout JSON contract. Class: implementation; ETA ~30-45min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-coordinator-w1/brief.md

PRE-FLIGHT FIRST: grep §2.1.1's stdout JSON shape before authoring. If shape diverges from brief §1 expected, STATUS_REPORT pm-argus + halt.

CRITICAL — LC-T14: Read keyfile at ~/.aletheia/keys/tier-c-harness-coordinator-w1.key (content) + mcp__aletheia__claim(key=<content>). NEVER pass path. NEVER quote bytes.

CRITICAL — LC-T16 FULL-CONSUMPTION: §2.1.1's stdout JSON shape is consumed verbatim. Coordinator MUST handle exact shape: {"name","agent_id","window","tmux_target","pid","parent_id"}. If §2.1.1 diverges, HALT + report — do NOT silently adapt.

CRITICAL — LC-T19: module-level `_log = logging.getLogger(__name__)` underscore-prefix (banked module-logger convention).

CRITICAL — LC-T18: coordinator uses orchestrator-ctl (Hermes-admin); does NOT touch Argus surface.

CRITICAL — A5 SEALED: scrub Aletheia keyfile bytes/hex/token-bytes from any logged subprocess output.

CRITICAL — SCOPE: livetest-multi-coordinator.py ONLY.
- Do NOT modify §2.1.1 spawn-primitive (reference only)
- Do NOT author chaos / smoke / cross-pm-probe / docs
- Do NOT execute live (Strategy 1; operator-procedures only in TEST-EXERCISES.md)
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Pre-flight: grep §2.1.1 stdout JSON; verify it matches brief §1 expected
4. Implementation per brief §2 (functional reqs 1-6): spawn_children + wait_for_active + teardown + CLI entry + safety guards
5. Author TEST-EXERCISES.md in workdir per brief §3 (operator-validation; NOT pytest)
6. Pre-CI: ruff check (if applicable) + python -m py_compile / mypy if available
7. Commit per brief §8 (-o flag MANDATORY; cd to /home/claude/Projects/argus-v2-livetest/)
8. §13 STATUS_REPORT to pm-argus per brief §6 (Hermes primary; L0 fallback)
9. After trace_id confirmed, `exit` clean (banked post-§13 lingering doctrine)

Strategy 1 dual-prong: no pytest; document operator procedures only. Quality > velocity.
PROMPTEOF

echo "[7/8] Tmux launch..."
tmux new-window -d -t "${TMUX_SESSION}:" -n "$TMUX_WINDOW" -c "$WORKDIR" \
    "claude --dangerously-load-development-channels server:hermes --session-id $SESSION_ID --model sonnet \"\$(cat $PROMPT_FILE)\""
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter
sleep 5; tmux send-keys -t "${TMUX_SESSION}:${TMUX_WINDOW}" Enter

echo "[8/8] Verify..."
sleep 15
orchestrator-ctl agent-list 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f\"  {a['agent_id']:50s} {a['status']:10s}\") for a in d.get('agents', []) if a['status']=='ACTIVE']"
echo "=== Agent: $AGENT_ID | Session: $SESSION_ID ==="
