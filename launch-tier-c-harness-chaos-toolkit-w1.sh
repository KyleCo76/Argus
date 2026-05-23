#!/bin/bash
# Launch tier-c-harness-chaos-toolkit-w1 — Tier C Wave-2 §2.1.4 chaos toolkit
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: implementation (sonnet 4.6, 200k ctx); ~30-45min wall-clock.
# Depends on: §2.1.1 spawn-primitive LANDED (consumed by chaos counter-tests).

set -e

AGENT_ID="tier-c-harness-chaos-toolkit-w1"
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
    "/home/claude/Projects/argus-v2-livetest/env.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src (Wave 2 depends on §2.1.1 LANDED)" >&2; exit 1; }
done

echo "[1b/8] Required binaries (pgrep, sqlite3, mount [for fs-readonly variant])..."
command -v pgrep >/dev/null || { echo "FAIL: pgrep missing" >&2; exit 1; }
command -v sqlite3 >/dev/null || { echo "FAIL: sqlite3 missing" >&2; exit 1; }
command -v kill >/dev/null || { echo "FAIL: kill missing" >&2; exit 1; }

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
You are tier-c-harness-chaos-toolkit-w1, a sonnet implementation worker. Parent: pm-argus.

Tier C Wave-2 §2.1.4: AUTHOR /home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh — failure-injection toolkit with 5 subcommands (daemon-kill / sidecar-sigkill / db-corrupt / tmux-pane-sigterm / filesystem-readonly). SEALED-MANDATE-GATED: refuse-to-run if LIVETEST_DATA_DIR unset OR non-livetest OR prod-PID. Class: implementation; ETA ~30-45min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-chaos-toolkit-w1/brief.md

CRITICAL — LC-T14: Read keyfile at ~/.aletheia/keys/tier-c-harness-chaos-toolkit-w1.key (content) + mcp__aletheia__claim(key=<content>). NEVER pass path. NEVER quote bytes.

CRITICAL — SEALED MANDATES (brief §2; refuse-to-run gates BEFORE any destructive op):
1. LIVETEST_DATA_DIR must be set
2. LIVETEST_DATA_DIR must contain 'argus-v2-livetest'
3. LIVETEST_DATA_DIR must NOT be system path (/, /home, /etc, /var, /usr, /opt, /root, /tmp)
4. PID must NOT equal PROD_DAEMON_PID
5. Refuse to run as root unless --allow-root (filesystem-readonly variant only)
6. Refuse if `/proc/$PROD_DAEMON_PID` exists AND matches --pid argument
7. Refuse if LIVETEST_DIR doesn't exist

Sealed contract — NEVER bypass. Script exits non-zero with clear stderr; NO destructive ops proceed.

CRITICAL — LC-T1: absolute paths everywhere in script.

CRITICAL — LC-T19: variable rebinding — `_` prefix for script-locals (`_PID`, `_VARIANT`).

CRITICAL — A5 SEALED: chaos toolkit must NEVER log keyfile bytes / token bytes / session-key bytes even when daemon dump produces them; scrub before evidence write.

CRITICAL — SCOPE: chaos-inject.sh ONLY.
- Do NOT execute the toolkit live (Strategy 1; operator-executed during §2.8 scenarios)
- Do NOT author coordinator / smoke / cross-pm-probe / docs
- Do NOT modify daemon code
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Read brief.md + reference patterns in livetest-ceo-launch.sh (sealed-mandate style)
4. Implementation per brief §1 (5 subcommands) + §2 (sealed mandates) + §4 (safety mandates)
5. Author TEST-EXERCISES.md per brief §3 (REVERT-PROVE counter-tests for each chaos op)
6. Pre-CI: `bash -n` syntax check; chmod 0755
7. Commit per brief §9 (-o flag MANDATORY)
8. §13 STATUS_REPORT to pm-argus per brief §7 (Hermes primary; L0 fallback)
9. After trace_id confirmed, `exit` clean

Strategy 1: no pytest; counter-tests are OPERATOR procedures. Quality > velocity.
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
