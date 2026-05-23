#!/bin/bash
# Launch tier-c-iter-2-driver-w1 — sonnet 4.6 driver (analog to iter-1 driver)
# Parent: pm-argus. Authorization: CEO #5 §13 fix-queue STAMP + iter-2 dispatch authorize 2026-05-23 17:25Z.
# Pattern: modeled on launch-tier-c-iter-1-driver-w1.sh; iter-2 re-executes 54 scenarios against fix-queue-LANDED state.

set -e

AGENT_ID="tier-c-iter-2-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md"
ITER1_BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md"
ITER1_RESULTS_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md"
FIX_QUEUE_RESULTS_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-iter-1-fix-queue-w1/fix-queue-results.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-fix-queue-iter-2-dispatch-authorize.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER1_BRIEF_FILE" "$ITER1_RESULTS_FILE" "$FIX_QUEUE_RESULTS_FILE" "$CEO5_STAMP_FILE" "$LIVETEST_DIR/env.sh" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable (incl P1 _auth module)..."
.venv/bin/python -c "import argus.ctl.claim_session, argus.ctl._auth, argus.claim.manager, argus.db, sqlite3" || { echo "FAIL: import gate (P1 _auth module check)" >&2; exit 1; }

echo "[1c/8] P1 LC-T21 auth gate verification (negative test)..."
NEGATIVE_OUT=$(LIVETEST_ALETHEIA_KEY=/tmp/iter2-launch-nonexistent.key argus-ctl claim-session iter2-launch-fake --no-verify-tmux 2>&1 || true)
echo "$NEGATIVE_OUT" | grep -q "auth: keyfile missing" || { echo "FAIL: P1 auth gate not active; got: $NEGATIVE_OUT" >&2; exit 1; }
echo "       P1 auth gate ACTIVE (rejects missing keyfile)"

echo "[1d/8] P2 LC-T22 MANIFEST ordering verification..."
# Extract scenario lines only (start with 'tier-c-'); take last 6 entries; expect all 6 chaos scripts present
LAST_6_CHAOS=$(grep '^tier-c-' "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" | tail -6 | grep -cE "tier-c-(06|31|32|33|36|37)" || true)
[ "$LAST_6_CHAOS" -eq 6 ] || { echo "FAIL: P2 chaos NOT at end of MANIFEST (last 6 scenario entries contain $LAST_6_CHAOS chaos scripts; expected 6)" >&2; exit 1; }
echo "       P2 chaos-at-end ORDERING applied (last 6 scenarios are all daemon-chaos)"

echo "[1e/8] 54 scripts present..."
SCRIPT_COUNT=$(ls "$LIVETEST_DIR/scenarios/tier-c/"tier-c-*-run.sh 2>/dev/null | wc -l)
[ "$SCRIPT_COUNT" -eq 54 ] || { echo "FAIL: expected 54 scripts; got $SCRIPT_COUNT" >&2; exit 1; }

echo "[1f/8] P3 livetest env.sh xxd encoding present..."
grep -q "xxd -p /etc/argus/break-glass.token" "$LIVETEST_DIR/env.sh" || { echo "FAIL: P3 env.sh xxd missing" >&2; exit 1; }

echo "[1g/8] P4 cross-pm-probe setup operational..."
( source "$LIVETEST_DIR/env.sh" >/dev/null 2>&1 && python3 "$LIVETEST_DIR/bin/cross-pm-api-probe.py" setup > /dev/null 2>&1 ) || { echo "FAIL: P4 probe setup non-operational" >&2; exit 1; }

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
You are tier-c-iter-2-driver-w1, a sonnet 4.6 WORKER (driver class). Parent: pm-argus.

Mission: re-execute Tier C 54 scenarios against fix-queue-LANDED state (P1 LC-T21 auth gate + P2 LC-T22 chaos-ordering + P3 SQL schema fixes + P4 cross-pm-probe setup all active). Target ≥30P/38 executable (≥79%) + zero CRITICAL findings sustained. Settled-or-iter-3 gate decision at §13.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md

Brief structure: §0 iter-2 vs iter-1 delta · §1 pre-flight (10 checks) · §2 Aletheia bootstrap · §3 Phase B test-CEO disposition · §4 Phase C monitoring · §5 Phase D verdict matrix + iter-1 delta · §6 §13 settled-or-iter-3 gate · §7 sealed disciplines · §8 timeline ~2-3hr · §9 references.

CRITICAL inputs (read AS NEEDED):
  - Iter-1 driver brief (execution shape; do NOT re-author Phase A): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md
  - Iter-1 Phase D results (baseline for delta comparison): /home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md
  - Fix-queue worker §13 results (what landed): /home/claude/Projects/kyle-projects/argus/tier-c-iter-1-fix-queue-w1/fix-queue-results.md
  - Fix-queue revert-prove (P1 evidence): /home/claude/Projects/kyle-projects/argus/tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md
  - CEO #5 §13 STAMP fix-queue + iter-2 authorize: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-fix-queue-iter-2-dispatch-authorize.md
  - MANIFEST.txt NEW ORDER: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt
  - 54 scripts at: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-2-driver-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture/log/print session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes. Shape-only metadata throughout.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T21 (LANDED P1): auth gates DB-validate; iter-2 MUST USE valid Aletheia key for argus-ctl calls. Worker keyfile (above) IS the canonical key. Do NOT log key bytes anywhere.

CRITICAL — LC-T22 (LANDED P2): chaos-at-end ordering — execute scenarios in NEW manifest order. Daemon-lifecycle chaos at positions 49-54. Expect daemon DOWN after position 49+.

CRITICAL — LC-T23 (PATTERN-tier n=2; DOCTRINE at n=3): if iter-2 discovers ANY new test script SQL schema drift, that's the n=3 promotion evidence — document in Phase D §6 banking.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+): send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

CRITICAL — Direct-execute fallback DOCTRINE (iter-1 banked at §8.6; CEO #5 n=2 path target): if test-CEO exits unexpectedly mid-chaos-batch (iter-1 evidence at scenario 34), AUTONOMOUSLY: (a) restart daemon if down; (b) run remaining scenarios DIRECTLY via bash; (c) STATUS_REPORT to pm-argus. This is the model autonomous-driver shape.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §3 Phase B: test-CEO disposition (RE-USE if healthy idle <70% ctx; else fresh-spawn via livetest-ceo-launch.sh) + iter-2 directive
5. Phase B state-doc + STATUS_REPORT
6. Brief §4 Phase C: monitor execution (cadence 15-20min; stall threshold 15min)
7. Brief §5 Phase D: aggregate results doc with iter-1 delta analysis
8. Brief §6 §13 STATUS_REPORT to pm-argus + settled-or-iter-3 recommendation
9. Worker exits cleanly post-§13

Settled criteria (per CEO §4):
- PASS rate ≥79% (≥30/38 executable)
- Zero CRITICAL findings sustained
- All P1-P4 verifications PASS (tier-c-51, tier-c-14, tier-c-41 confirmed)
- No new MEDIUM+ findings discovered

Quality > velocity. ETA ~2-3hr per brief §8.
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
