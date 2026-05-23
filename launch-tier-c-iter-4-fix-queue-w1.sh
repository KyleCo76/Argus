#!/bin/bash
# Launch tier-c-iter-4-fix-queue-w1 — sonnet 4.6 PR-A class worker (iter-4 fix-queue)
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-3 driver + iter-4 P5-P8 + auto-settle carry-forward 2026-05-23 19:15Z.

set -e

AGENT_ID="tier-c-iter-4-fix-queue-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-fix-queue-worker-brief.md"
ITER3_DRIVER_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md"
ITER3_ELEVATION="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-section-13-elevation-to-ceo.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER3_DRIVER_RESULTS" "$ITER3_ELEVATION" "$CEO5_STAMP_FILE" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" "$LIVETEST_DIR/scenarios/tier-c/tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh" "$LIVETEST_DIR/scenarios/tier-c/tier-c-27-concurrency-break-glass-mint-race-run.sh" "$LIVETEST_DIR/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable..."
.venv/bin/python -c "import argus.ctl._auth, sqlite3, argus.claim.manager" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] argus-ctl available..."
which argus-ctl > /dev/null || { echo "FAIL: argus-ctl missing" >&2; exit 1; }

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
echo "[6/8] Session: $SESSION_ID (sonnet 4.6)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-c-iter-4-fix-queue-w1, a sonnet 4.6 PR-A class WORKER (iter-4 fix-queue). Parent: pm-argus.

Mission: land iter-4 4-priority fix-queue + smoke-PASS. Project ≥34/38 excl-ENV (≥89.5%) iter-4 PASS rate post-driver. Tier C SETTLE candidate at iter-4 driver §13 (AUTO-SETTLE pre-positioned per CEO carry-forward). CEO #5 §13 STAMP iter-3 driver + Path A iter-4 authorized.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-fix-queue-worker-brief.md

Brief structure: §0 Aletheia bootstrap · §1 pre-flight (8 checks) · §2 P5 tier-c-18 dup-rejected REAL bug · §3 P6 tier-c-27 mint-race REAL bug · §4 P7 tier-c-32 sidecar cleanup · §5 P8 ENV cluster expansion (08) · §6 commit + smoke-PASS · §7 §13 surface · §8 sealed disciplines · §9 timeline ~15-45min · §10 iter-4 driver handoff.

CRITICAL inputs (read AS NEEDED):
  - Iter-3 driver Phase D (P5/P6/P7 sources): /home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md
  - PM-Argus iter-3 §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-section-13-elevation-to-ceo.md
  - CEO #5 §13 STAMP iter-3 + iter-4 auth: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md
  - P5 script: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh
  - P6 script: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-27-concurrency-break-glass-mint-race-run.sh
  - P7 script: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh
  - MANIFEST.txt (P8 target): /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-4-fix-queue-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED throughout.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T28 CANDIDATE (BANKED n=2; CEO §7.2): cascade removal unmasks pre-existing bugs in downstream scenarios. Apply to P5+P6+P7 investigation: do NOT assume cascade-only; investigate INDEPENDENT root causes. If discover MORE cascade-unmask evidence, bank as iter-4 candidate → DOCTRINE-promotion n=3+.

CRITICAL — Iter-N §13 HYPOTHESES DOCTRINE n=7+ tri-layer: my elevation P5+P6+P7 diagnoses are HYPOTHESES; investigate at fix attempt; document actual root cause discovered. Authority to broaden investigation.

CRITICAL — Worker-self-applies banked doctrines DOCTRINE n=4 (CEO PROMOTED): cite + apply relevant doctrines from memory without prompting. Cross-ref `feedback_sqlite_null_distinct_in_partial_unique` for P6 break-glass-mint-race.

CRITICAL — PM commit -o flag ALWAYS per feedback_pm_commit_always_use_dash_o_flag.

CRITICAL — Revert-prove for P5 IF security-critical/argus-source-change (per `feedback_proxy_assertion_reviewer_side_code_trace_load_bearing` precedent).

CRITICAL — Worker post-§13 explicit-exit per DOCTRINE n=8+.

PR-A class commit authority: worker has DIRECT commit authority for fix-queue artifacts.

Sequence:
1. Aletheia bootstrap (LC-T14)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Brief §1 pre-flight (8 checks; fail-fast)
4. Brief §2 P5: investigate + fix tier-c-18 dup_rejected (REAL bug; root-cause analysis)
5. Brief §3 P6: investigate + fix tier-c-27 mint-race (REAL bug; concurrency/schema)
6. Brief §4 P7: investigate + fix tier-c-32 sidecar-sigkill (NEW finding)
7. Brief §5 P8: classification expansion (08 → ENV-LIMIT cluster docs)
8. Brief §6 commit (-o flag) + smoke-PASS forward + revert-prove if security
9. Brief §7 §13 STATUS_REPORT to pm-argus + write fix-queue-results.md
10. Worker exits cleanly post-§13

Quality > velocity. ETA ~15-45min per brief §9.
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
