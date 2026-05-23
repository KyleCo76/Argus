#!/bin/bash
# Launch tier-c-iter-4-driver-w1 — sonnet 4.6 driver (Tier C SETTLE candidate)
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-4 fix-queue + iter-4 driver + AUTO-SETTLE carry-forward 2026-05-23 19:40Z.

set -e

AGENT_ID="tier-c-iter-4-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md"
ITER3_DRIVER_BRIEF="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md"
ITER3_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md"
ITER4_FIX_QUEUE_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-4-fix-queue-w1/fix-queue-results.md"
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
for src in "$BRIEF_FILE" "$ITER3_DRIVER_BRIEF" "$ITER3_RESULTS" "$ITER4_FIX_QUEUE_RESULTS" "$CEO5_STAMP_FILE" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable (P1+P6 argus modules)..."
.venv/bin/python -c "import argus.ctl._auth, argus.lifecycle.break_glass, sqlite3" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] Iter-4 P5/P6 livetest commit efea5af present..."
( cd "$LIVETEST_DIR" && git log --oneline -10 | grep -q efea5af ) || { echo "FAIL: livetest efea5af missing" >&2; exit 1; }

echo "[1d/8] Iter-4 P6 argus commit d81cceb present..."
( cd /home/claude/Projects/kyle-projects/argus && git log --oneline -10 | grep -q d81cceb ) || { echo "FAIL: argus d81cceb missing" >&2; exit 1; }

echo "[1e/8] MANIFEST.txt P8 ENV cluster expanded (08 in chaos-at-end)..."
LAST_7_DAEMON_CHAOS=$(grep '^tier-c-' "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" | tail -7 | grep -cE "tier-c-(06|08|31|32|33|36|37)" || true)
[ "$LAST_7_DAEMON_CHAOS" -eq 7 ] || { echo "FAIL: P8 not applied; last 7 = $LAST_7_DAEMON_CHAOS" >&2; exit 1; }

echo "[1f/8] 54 scripts present..."
SCRIPT_COUNT=$(ls "$LIVETEST_DIR/scenarios/tier-c/"tier-c-*-run.sh 2>/dev/null | wc -l)
[ "$SCRIPT_COUNT" -eq 54 ] || { echo "FAIL: expected 54 scripts" >&2; exit 1; }

echo "[1g/8] P4 cross-pm-probe still operational..."
( source "$LIVETEST_DIR/env.sh" >/dev/null 2>&1 && python3 "$LIVETEST_DIR/bin/cross-pm-api-probe.py" setup > /dev/null 2>&1 ) || { echo "FAIL: probe setup" >&2; exit 1; }

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing" >&2; exit 1; }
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
You are tier-c-iter-4-driver-w1, a sonnet 4.6 WORKER (driver class). Parent: pm-argus.

Mission: re-execute Tier C 54 scenarios against iter-4 fix-queue LANDED state. Target ≥34/38 excl-ENV (≥89.5%). **Tier C SETTLES AUTOMATICALLY** at this verdict if 4 AUTO-SETTLE criteria met (CEO §13 STAMP iter-4 fix-queue + AUTO-SETTLE CARRY-FORWARD per CEO §6).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md

Brief structure: §0 iter-4 delta · §1 pre-flight · §2 Aletheia · §3 Phase B · §4 Phase C · §5 Phase D + AUTO-SETTLE check · §6 §13 surface · §7 sealed disciplines · §8 timeline ~20-40min · §9 refs.

CRITICAL inputs:
  - Iter-3 driver brief (execution shape): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md
  - Iter-3 Phase D (baseline 31 PASS): /home/claude/Projects/kyle-projects/argus/tier-c-iter-3-driver-w1/tier-c-iter-3-results.md
  - Iter-4 fix-queue results: /home/claude/Projects/kyle-projects/argus/tier-c-iter-4-fix-queue-w1/fix-queue-results.md
  - CEO #5 STAMP iter-3 driver + AUTO-SETTLE carry-forward: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-3-iter-4-authorize.md
  - PM-Argus iter-4 fix-queue §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-fix-queue-section-13-elevation-to-ceo.md
  - MANIFEST.txt: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt

CRITICAL — LC-T14: read ~/.aletheia/keys/tier-c-iter-4-driver-w1.key content + claim(key=<content>). A5 SEALED.

CRITICAL — LC-T1, LC-T21 use, LC-T22 + EXTENSION, LC-T28 DOCTRINE n=3 (cascade-unmask; if surprise FAIL surfaces, investigate INDEPENDENTLY), iter-N §13 HYPOTHESES DOCTRINE n=8+, worker-self-applies DOCTRINE n=5, driver autonomy n=3 (direct-execute fallback), PARENT-class IDLE-only n=4, CC TUI /compact render hang workaround.

CRITICAL — AUTO-SETTLE 4 criteria (CEO §6 carry-forward):
1. PASS rate excl-ENV (06/08/31/36/37 — 5 scenarios) ≥86%
2. Zero regressions (no iter-3-PASS → iter-4-FAIL)
3. Zero CRITICAL findings sustained
4. ENV-LIMIT cluster (06/08/31/36/37) classified as Kyle-ack harness-gap

IF ALL MET → STATUS_REPORT to pm-argus: "iter-4 SETTLED-CANDIDATE; all 4 criteria MET; ready for PM-Argus settled relay direct to CEO + Kyle Discord ack per CEO §6 carry-forward."
IF ANY MISSED → STATUS_REPORT: "iter-4 ESCALATION REQUIRED; criterion <N> missed; <details>."
IF NEW CRITICAL → IMMEDIATE STATUS_REPORT; emergency §13 elevation.

Sequence: 1. Aletheia bootstrap → 2. Bootstrap-ack STATUS_REPORT → 3. Pre-flight → 4. Phase B → 5. Phase C → 6. Phase D + AUTO-SETTLE check → 7. §13 STATUS_REPORT → 8. Exit cleanly.

Quality > velocity. ETA ~20-40min per brief §8.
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
