#!/bin/bash
# Launch tier-d-w3-sudo-mock-fs — sonnet 4.6 PR-A class worker (Tier D Wave-3)
# Parent: pm-argus. Authorization: CEO #5 Wave-3 COMBINED PARALLEL 2026-05-24 ~00:50Z.
# Mission: unblock tier-c-36 via mock-fs (no sudo) → +1 PASS → Tier C effective 39/42 = 92.9%.

set -e

AGENT_ID="tier-d-w3-sudo-mock-fs"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-24-pm-argus-tier-d-w3-sudo-mock-fs-brief.md"
TIER_D_HANDOFF="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$TIER_D_HANDOFF" "$LIVETEST_DIR/scenarios/tier-c/tier-c-36-chaos-filesystem-readonly-mid-write-run.sh" "$LIVETEST_DIR/bin/chaos-inject.sh" "$LIVETEST_DIR/env.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] sudo availability check..."
sudo -n true 2>&1 | grep -q "password" && echo "       no-sudo confirmed (mock-fs path required)" || echo "       WARN: sudo MAY be available"

echo "[1c/8] livetest daemon (Wave-1 systemd supervisor)..."
systemctl --user status orchestrator-livetest > /dev/null 2>&1 && echo "       supervisor ACTIVE" || echo "       WARN: supervisor inactive (worker may need start)"

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE" >&2; exit 1; }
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
You are tier-d-w3-sudo-mock-fs, a sonnet 4.6 PR-A class WORKER (Tier D Wave-3 parallel; sibling: tier-d-w3-dup-registry). Parent: pm-argus.

Mission: unblock tier-c-36-chaos-filesystem-readonly-mid-write via mock-fs path (no sudo). Targets +1 PASS → Tier C effective 39/42 = 92.9%. Kyle directive 22:20Z: sonnet DEFAULT for code workers (cost discipline; sonnet 4.6 substantive-fix velocity DOCTRINE n=11+).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-24-pm-argus-tier-d-w3-sudo-mock-fs-brief.md

Brief structure: §0 Aletheia bootstrap · §1 pre-flight (5 checks) · §2 scope + 4 hypotheses (H1 tmpfs/unshare, H2 chmod-w, H3 FUSE, H4 ENV-LIMIT-doc-acceptance) · §3 implementation · §4 acceptance · §5 commit + §13 surface · §6 sealed disciplines · §7 timeline ~15-30min · §8 references.

CRITICAL inputs:
  - Tier D forward scope handoff §2.2 (authoritative spec)
  - tier-c-36 script: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-36-chaos-filesystem-readonly-mid-write-run.sh
  - chaos-inject.sh: /home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh
  - Wave-1 results (systemd parity reference): tier-d-w1-daemon-supervisor/results.md
  - Wave-2 §2.6 results (chaos investigation pattern): tier-d-w2-sidecar-kill-investigation/RESULTS.md

CRITICAL — LC-T14: ~/.aletheia/keys/tier-d-w3-sudo-mock-fs.key content → claim(key=<content>). A5 SEALED: NEVER log/print key bytes anywhere.

CRITICAL — LC-T1: ABSOLUTE paths throughout (worker workdir is subdir-of-checkout, NOT a worktree; relative paths nest incorrectly).

CRITICAL — LC-T32 DOCTRINE n=2: REVERT-PROVE REQUIRED for shared-infrastructure changes (chaos-inject.sh IS shared). Document in tier-d-w3-sudo-mock-fs/REVERT-PROVE.md.

CRITICAL — LC-T34 DOCTRINE n=2 (teardown parity): any new mount/tmpfs requires umount in teardown script.

CRITICAL — iter-N §13 HYPOTHESES DOCTRINE n=11+: brief 4 hypotheses are ALL hypotheses; investigate empirically; H4 acceptance-as-ENV-LIMIT is acceptable outcome if H1+H2+H3 not viable.

CRITICAL — LC-T28 DOCTRINE n=3: cascade resolution may unmask additional issues (re-test adjacent chaos scenarios post-fix).

CRITICAL — Worker-self-applies DOCTRINE n=8+: cite + apply relevant banked memories without prompting.

CRITICAL — Sonnet default for code workers (Kyle directive 22:20Z; feedback_sonnet_default_for_code_workers_kyle_directive.md).

CRITICAL — PM commit -o flag ALWAYS (feedback_pm_commit_always_use_dash_o_flag).

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+); await pm-argus `exit` send-keys post-§13.

PARALLEL SIBLING: tier-d-w3-dup-registry running concurrently in different scope (livetest-multi-coordinator.py). Independent — no coordination required.

Sequence:
1. Aletheia bootstrap (claim with keyfile content)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Pre-flight (5 checks; fail-fast → STAGE-STATE doc + STOP)
4. Read tier-c-36 script + chaos-inject.sh; identify exact mount/sudo dependency
5. Apply H1 first (tmpfs + unshare -r); if fails → H2 (chmod -w); if fails → H4 (document upgrade)
6. Fix at appropriate layer (chaos-inject.sh OR tier-c-36 script)
7. LC-T34 teardown parity: add umount/cleanup to teardown if mount added
8. LC-T32 revert-prove cycle (with-fix → without-fix → with-fix; document)
9. Forward smoke-PASS: re-run tier-c-36 post-fix
10. Commit (-o flag) + write RESULTS.md + §13 STATUS_REPORT to pm-argus
11. Worker await pm-argus exit post-§13

Quality > velocity. ETA ~15-30min per brief §7.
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
