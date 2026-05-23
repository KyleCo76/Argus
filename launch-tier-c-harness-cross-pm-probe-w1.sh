#!/bin/bash
# Launch tier-c-harness-cross-pm-probe-w1 — Tier C Wave-2 §2.1.5 cross-PM API probe
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: implementation (sonnet 4.6, 200k ctx); ~30-45min wall-clock.
# Depends on: §2.1.1 spawn-primitive LANDED.

set -e

AGENT_ID="tier-c-harness-cross-pm-probe-w1"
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

echo "[1b/8] Required binaries (python3, argus-ctl)..."
command -v python3 >/dev/null || { echo "FAIL: python3 missing" >&2; exit 1; }
command -v argus-ctl >/dev/null || { echo "FAIL: argus-ctl missing" >&2; exit 1; }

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
You are tier-c-harness-cross-pm-probe-w1, a sonnet implementation worker. Parent: pm-argus.

Tier C Wave-2 §2.1.5: AUTHOR /home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py — Python helper that exercises LC-T18 cross-PM scope boundary (peer-PM access to Argus surface via process-launch + Hermes substrate). Class: implementation; ETA ~30-45min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-cross-pm-probe-w1/brief.md

LC-T18 BACKGROUND (brief §1): Hermes = messaging CORE (wake-pump + injection + storage); Argus = messaging ROUTER (CLI surface; session state.db). Inter-op via Hermes-plugin-FOR-Argus, NOT in-process API in Argus. Cross-PM access via (a) process-launch: peer invokes argus-ctl with peer key against Argus session (auth gate rejects cross-scope); (b) Hermes substrate: REQUEST_INFO via mcp__hermes__send_message (symmetric peer-PM route).

CRITICAL — LC-T14: Read keyfile at ~/.aletheia/keys/tier-c-harness-cross-pm-probe-w1.key (content) + mcp__aletheia__claim(key=<content>). NEVER pass path. NEVER quote bytes.

CRITICAL — LC-T19: module-level `_log = logging.getLogger(__name__)` underscore-prefix.

CRITICAL — A5 SEALED: scrub Aletheia keyfile bytes/hex/token-bytes/session-key-bytes/break-glass-token bytes from captured stderr/stdout before evidence emission.

CRITICAL — LC-T18 boundary IS the test subject — understand boundary before authoring; do NOT test fictitious in-process APIs.

CRITICAL — SCOPE: cross-pm-api-probe.py ONLY.
- Do NOT execute probe live (Strategy 1; operator-procedures in TEST-EXERCISES.md)
- Do NOT author coordinator / chaos / smoke / docs
- Do NOT modify Argus or Hermes daemon code
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Read brief.md + LC-T18 banked context
4. Implementation per brief §2 (setup helpers + 4 probe ops + CLI entry + safety guards)
5. Author TEST-EXERCISES.md per brief §3 (REVERT-PROVE counter-tests)
6. Pre-CI: ruff check (if applicable) + py_compile / mypy
7. Commit per brief §8 (-o flag MANDATORY)
8. §13 STATUS_REPORT to pm-argus per brief §6 (Hermes primary; L0 fallback)
9. After trace_id confirmed, `exit` clean

Strategy 1: no pytest; operator-procedures only. Quality > velocity.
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
