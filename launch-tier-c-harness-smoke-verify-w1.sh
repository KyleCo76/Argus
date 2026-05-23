#!/bin/bash
# Launch tier-c-harness-smoke-verify-w1 — Tier C Wave-3 §2.1.6 smoke verify
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: implementation (sonnet 4.6, 200k ctx); ~30min wall-clock.
# Depends on: §2.1.1 spawn-primitive + §2.1.2 coordinator LANDED.

set -e

AGENT_ID="tier-c-harness-smoke-verify-w1"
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
    "/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py" \
    "/home/claude/Projects/argus-v2-livetest/env.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src (Wave 3 depends on §2.1.1 + §2.1.2 LANDED)" >&2; exit 1; }
done
[ -x "/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh" ] || { echo "FAIL: livetest-multi-spawn.sh not executable" >&2; exit 1; }
[ -x "/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py" ] || { echo "FAIL: livetest-multi-coordinator.py not executable" >&2; exit 1; }

echo "[1b/8] Required binaries (python3, jq optional)..."
command -v python3 >/dev/null || { echo "FAIL: python3 missing" >&2; exit 1; }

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
You are tier-c-harness-smoke-verify-w1, a sonnet implementation worker. Parent: pm-argus.

Tier C Wave-3 §2.1.6: AUTHOR /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh — smoke-test exercising minimal multi-session workflow end-to-end. THIS IS TIER C iter-1 HARD-GATE per DRAFT-1 §0.5 (smoke-PASS required BEFORE iter-1 driver dispatch). Class: implementation; ETA ~30min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-smoke-verify-w1/brief.md

CRITICAL — LC-T14: Read keyfile at ~/.aletheia/keys/tier-c-harness-smoke-verify-w1.key (content) + mcp__aletheia__claim(key=<content>). NEVER pass path. NEVER quote bytes.

CRITICAL — Pre-flight: verify §2.1.1 + §2.1.2 deliverables EXIST and are executable (brief §1). If either missing, STATUS_REPORT pm-argus + halt.

CRITICAL — N=10 STRESS MINI-VALIDATION (brief §2 step 7): smoke MUST include N=10 spawn-and-teardown to REVERT-PROVE discovery worker EXISTING-CAP-OK verdict at runtime. Closes verdict caveat §8.4 (static-analysis-only).

CRITICAL — SEALED MANDATES (brief §5): refuse if LIVETEST_DIR unset / non-livetest; refuse if main-fleet agents would be affected; A5 SEALED scrub auth credentials from emitted JSON; refuse if LIVETEST_DATA_DIR overlaps main-fleet paths.

CRITICAL — SCOPE: verify_multi_session_harness.sh ONLY.
- Do NOT execute against live daemon (Strategy 1; operator executes during iter-1 readiness check)
- Do NOT author other harness deliverables
- Do NOT modify daemon code
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Read brief.md fully + read §2.1.1 spawn-primitive + §2.1.2 coordinator source as consumption reference
4. Implementation per brief §2 (workflow steps 1-7) + §3 (script structure) + §4 (pass criteria) + §5 (sealed mandates)
5. Author TEST-EXERCISES.md per brief §6 (counter-tests; OPERATOR procedures)
6. Pre-CI: `bash -n` syntax check; chmod 0755
7. Commit per brief §11 (-o flag MANDATORY)
8. §13 STATUS_REPORT to pm-argus per brief §9 (Hermes primary; L0 fallback)
9. After trace_id confirmed, `exit` clean

Strategy 1: no pytest; smoke script IS designed for operator execution but worker authoring only. Quality > velocity.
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
