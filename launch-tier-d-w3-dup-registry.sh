#!/bin/bash
# Launch tier-d-w3-dup-registry — sonnet 4.6 PR-A class worker (Tier D Wave-3)
# Parent: pm-argus. Authorization: CEO #5 Wave-3 COMBINED PARALLEL 2026-05-24 ~00:50Z.
# Mission: replace implicit tmux-name dup-detection with explicit name registry (LC-T27 promotion).

set -e

AGENT_ID="tier-d-w3-dup-registry"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-24-pm-argus-tier-d-w3-dup-registry-brief.md"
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
for src in "$BRIEF_FILE" "$TIER_D_HANDOFF" "$LIVETEST_DIR/bin/livetest-multi-coordinator.py" "$LIVETEST_DIR/bin/livetest-teardown.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] State baseline (LC-T34 parity check)..."
KEY_COUNT=$(sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;" 2>/dev/null || echo "ERR")
echo "       baseline livetest-% un-revoked keys: $KEY_COUNT (target 0 post-iter-5 P9)"

echo "[1c/8] livetest daemon (Wave-1 systemd supervisor)..."
systemctl --user status orchestrator-livetest > /dev/null 2>&1 && echo "       supervisor ACTIVE" || echo "       WARN: supervisor inactive"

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
You are tier-d-w3-dup-registry, a sonnet 4.6 PR-A class WORKER (Tier D Wave-3 parallel; sibling: tier-d-w3-sudo-mock-fs). Parent: pm-argus.

Mission: replace livetest-multi-coordinator.py implicit tmux-name dup-detection with explicit name registry (in-coordinator dict + JSON persistence + LC-T34 teardown integration). No immediate PASS gain; prevents future regressions across daemon restarts (LC-T27 promotion path).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-24-pm-argus-tier-d-w3-dup-registry-brief.md

Brief structure: §0 Aletheia bootstrap · §1 pre-flight (5 checks) · §2 scope + 3 hypotheses (H1 in-coordinator-dict+JSON, H2 SQLite-table, H3 reuse-aletheia-keys-table) · §3 implementation · §4 acceptance · §5 commit + §13 surface · §6 sealed disciplines · §7 timeline ~20-40min · §8 references.

CRITICAL inputs:
  - Tier D forward scope handoff §2.3 (authoritative spec)
  - Coordinator: /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py
  - Teardown script: /home/claude/Projects/argus-v2-livetest/bin/livetest-teardown.sh
  - LC-T27 origin: tier-c-iter-3-fix-queue-w1/fix-queue-results.md §6.3
  - W2 §2.5 audit precedent (teardown-parity pattern): tier-d-w2-teardown-parity-audit/PARITY-AUDIT.md
  - LC-T34 memory: ~/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/feedback_lc_t34_teardown_parity_principle.md

CRITICAL — LC-T14: ~/.aletheia/keys/tier-d-w3-dup-registry.key content → claim(key=<content>). A5 SEALED: NEVER log/print key bytes.

CRITICAL — LC-T1: ABSOLUTE paths throughout (worker workdir is subdir-of-checkout, NOT a worktree).

CRITICAL — LC-T32 DOCTRINE n=2: REVERT-PROVE REQUIRED for shared-infrastructure changes (coordinator IS shared infrastructure). Document in tier-d-w3-dup-registry/REVERT-PROVE.md. Cycle: Phase 1 (with-registry) → Phase 2 (without-registry; revert + verify dup-collision returns) → Phase 3 (restore registry + verify dup-blocked).

CRITICAL — LC-T34 DOCTRINE n=2 (teardown parity): registry state (JSON file) MUST be cleaned in teardown OR coordinator-internal cleanup. Verify spawn(N) + teardown(N) → registry empty (baseline parity).

CRITICAL — iter-N §13 HYPOTHESES DOCTRINE n=11+: brief 3 implementation hypotheses are ALL hypotheses; H1 (in-coordinator dict + JSON persist) is RECOMMENDATION; investigate before locking.

CRITICAL — LC-T27 PROMOTION CANDIDATE: this brief is direct application; surface promotion to n=2 in §13 surface if implementation lands cleanly.

CRITICAL — Worker-self-applies DOCTRINE n=8+: cite + apply relevant banked memories without prompting.

CRITICAL — Sonnet default for code workers (Kyle directive 22:20Z; feedback_sonnet_default_for_code_workers_kyle_directive.md).

CRITICAL — PM commit -o flag ALWAYS (feedback_pm_commit_always_use_dash_o_flag).

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+); await pm-argus `exit` send-keys post-§13.

PARALLEL SIBLING: tier-d-w3-sudo-mock-fs running concurrently in different scope (chaos-inject.sh + tier-c-36). Independent — no coordination required.

Sequence:
1. Aletheia bootstrap (claim with keyfile content)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Pre-flight (5 checks; fail-fast → STAGE-STATE doc + STOP)
4. Read coordinator current dup-detection logic (search tmux + window-name + spawn collision)
5. Identify exact spawn call sites + teardown integration points
6. Apply H1 (in-coordinator set + JSON persist at ~/run/orchestrator-livetest/spawn-registry.json)
7. Update spawn() pre-spawn check + teardown() registry cleanup
8. LC-T34 teardown parity verification (spawn 3 + teardown → registry empty)
9. LC-T32 revert-prove cycle 3/3 (document)
10. Commit (-o flag) + write RESULTS.md + §13 STATUS_REPORT to pm-argus
11. Worker await pm-argus exit post-§13

Quality > velocity. ETA ~20-40min per brief §7.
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
