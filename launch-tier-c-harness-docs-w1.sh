#!/bin/bash
# Launch tier-c-harness-docs-w1 — Tier C Wave-4 §2.1.7 multi-session harness docs
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: documentation (sonnet 4.6, 200k ctx); ~20-30min wall-clock.
# Depends on: §2.1.1-§2.1.6 LANDED (or stub-then-fill alongside §2.1.6).

set -e

AGENT_ID="tier-c-harness-docs-w1"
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
    "/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md" \
    "/home/claude/Projects/argus-v2-livetest/env.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src (Wave 4 depends on Waves 1-3 LANDED or stub-then-fill — abort if §2.1.1 missing)" >&2; exit 1; }
done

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
You are tier-c-harness-docs-w1, a sonnet documentation worker. Parent: pm-argus.

Tier C Wave-4 §2.1.7: AUTHOR /home/claude/Projects/argus-v2-livetest/MULTI-SESSION-HARNESS.md — operator + worker docs for Tier C multi-session test harness. Class: documentation; ETA ~20-30min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-docs-w1/brief.md

CRITICAL — LC-T14: Read keyfile at ~/.aletheia/keys/tier-c-harness-docs-w1.key (content) + mcp__aletheia__claim(key=<content>). NEVER pass path. NEVER quote bytes.

CRITICAL — STUB-THEN-FILL: if dispatched before §2.1.6 (smoke) LANDS, author docs §1.1+§1.2+§1.4+§1.5+§1.6 STUBS first; fill §1.3 usage examples §1.5 known limitations AFTER §2.1.6 LANDS. Worker decides at runtime by checking presence of verify_multi_session_harness.sh.

CRITICAL — A5 SEALED: doc must NEVER contain example output that includes keyfile bytes/hex/token bytes.

CRITICAL — BRIEF §2 brief-author full-consumption: every command-block in §1.3 usage examples MUST be syntactically valid + path-checked. Verify each documented command runs (without executing destructively — read script content + dry-run logic). LC-T16 doctrine extends to docs.

CRITICAL — Cite DISCOVERY-VERDICT.md §5 + §8 verbatim in §1.5 known limitations (concurrent-session cap; agent_id uniqueness invariant; admin REP serialization; static-analysis-only caveats).

CRITICAL — SCOPE: MULTI-SESSION-HARNESS.md ONLY.
- Do NOT modify any of the harness deliverables (§2.1.1-§2.1.6); REFERENCE only
- Do NOT execute any harness scripts
- Do NOT modify daemon code
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Pre-flight: which deliverables exist? (per brief §3 stub-then-fill alternative)
4. Read all reference materials: §2.1.1-§2.1.6 sources + DISCOVERY-VERDICT.md + livetest env.sh + livetest LAUNCH-FLOW.md
5. Author MULTI-SESSION-HARNESS.md per brief §1 (sections §1.1-§1.6); ~300-500 lines target
6. Pre-CI: markdown structure check (lint if available); verify all command-blocks parseable
7. Commit per brief §6 (-o flag MANDATORY)
8. §13 STATUS_REPORT to pm-argus per brief §4 (Hermes primary; L0 fallback)
9. After trace_id confirmed, `exit` clean

Strategy 1: no execution of any harness scripts; docs only. Quality > velocity.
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
