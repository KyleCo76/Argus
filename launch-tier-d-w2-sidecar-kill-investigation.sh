#!/bin/bash
# Launch tier-d-w2-sidecar-kill-investigation — sonnet 4.6 PR-A class worker (Tier D Wave-1)
# Parent: pm-argus. Authorization: Kyle directive 22:20Z (PROCEED Tier D; sonnet default).

set -e

AGENT_ID="tier-d-w2-sidecar-kill-investigation"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-d-w2-sidecar-kill-investigation-brief.md"
TIER_D_HANDOFF="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md"
TIER_C_SETTLED="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-SETTLED-relay-to-ceo-and-kyle-discord-ack.md"
ITER5_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-5-driver-w1/tier-c-iter-5-results.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$TIER_D_HANDOFF" "$TIER_C_SETTLED" "$ITER5_RESULTS" "$LIVETEST_DIR/bin/livetest-daemon-start.sh" "$LIVETEST_DIR/env.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Supervisor options inventory..."
systemctl --version > /dev/null 2>&1 && echo "       systemd: AVAILABLE" || echo "       systemd: not available"
which supervisorctl > /dev/null 2>&1 && echo "       supervisord: AVAILABLE" || echo "       supervisord: not available"
echo "       bash watchdog: always available (Option C fallback)"

echo "[1c/8] livetest daemon currently running..."
pgrep -f orchestrator-daemon > /dev/null && echo "       daemon ACTIVE" || echo "       WARN: daemon DOWN (worker may need to start it)"

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing" >&2; exit 1; }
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
echo "[6/8] Session: $SESSION_ID (sonnet 4.6 — Kyle directive 22:20Z)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-d-w2-sidecar-kill-investigation, a sonnet 4.6 PR-A class WORKER (Tier D Wave-1). Parent: pm-argus.

Mission: implement livetest daemon supervisor (Tier D §2.1). UNBLOCKS 5-scenario ENV cluster (06/08/31/36/37) — HIGH priority for V3 button-up. Kyle directive 22:20Z: sonnet DEFAULT for code workers (cost discipline; sonnet 4.6 substantive-fix velocity DOCTRINE n=9 applies).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-d-w2-sidecar-kill-investigation-brief.md

Brief structure: §0 Aletheia bootstrap · §1 pre-flight (6 checks) · §2 scope + 3 supervisor option approaches · §3 acceptance criteria · §4 commit + §13 surface · §5 sealed disciplines · §6 timeline ~10-20min · §7 references.

CRITICAL inputs:
  - Tier D forward scope handoff (authoritative spec): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md §2.1
  - Tier C SETTLED relay: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-SETTLED-relay-to-ceo-and-kyle-discord-ack.md
  - Tier C iter-5 driver Phase D (ENV-cluster baseline): /home/claude/Projects/kyle-projects/argus/tier-c-iter-5-driver-w1/tier-c-iter-5-results.md
  - Primary target: /home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh
  - env: /home/claude/Projects/argus-v2-livetest/env.sh

CRITICAL — LC-T14: ~/.aletheia/keys/tier-d-w2-sidecar-kill-investigation.key content → claim(key=<content>). A5 SEALED.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T32 DOCTRINE n=2: REVERT-PROVE REQUIRED for shared-infrastructure changes (daemon supervisor IS shared infrastructure). Document in tier-d-w2-sidecar-kill-investigation/REVERT-PROVE.md.

CRITICAL — LC-T34 candidate (teardown parity): verify supervisor STOP is clean (no orphan supervisor processes); teardown script may need update.

CRITICAL — iter-N §13 HYPOTHESES DOCTRINE n=11+: brief approach (Option A systemd / B supervisord / C bash watchdog) is HYPOTHESIS based on availability; investigate at pre-flight 1.3; choose appropriate option.

CRITICAL — Worker-self-applies DOCTRINE n=7: cite + apply relevant banked memories from memory dir without prompting.

CRITICAL — Sonnet default for code workers (Kyle directive 22:20Z; feedback_sonnet_default_for_code_workers_kyle_directive.md): THIS BRIEF demonstrates default.

CRITICAL — PM commit -o flag ALWAYS per feedback_pm_commit_always_use_dash_o_flag.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+).

Sequence:
1. Aletheia bootstrap
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Pre-flight (6 checks; fail-fast → STAGE-STATE doc + STOP)
4. Investigate supervisor options (Option A systemd / B supervisord / C bash watchdog); choose per availability + document choice
5. Implement supervisor + update livetest-daemon-start.sh (preserve PROD_DAEMON_PID guard + --data-dir flag)
6. Revert-prove cycle (LC-T32; manual SIGKILL + verify auto-respawn + restore + verify)
7. Forward smoke-PASS: re-run tier-c-06/08/31/37 → expect PASS (tier-c-36 needs §2.2 sudo work; OK to defer)
8. Commit (-o flag) + write results.md + §13 STATUS_REPORT to pm-argus
9. Worker exits cleanly post-§13

Quality > velocity. ETA ~10-20min per brief §6.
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
