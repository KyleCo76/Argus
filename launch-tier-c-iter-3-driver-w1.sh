#!/bin/bash
# Launch tier-c-iter-3-driver-w1 — sonnet 4.6 driver (analog to iter-2 driver)
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-3 fix-queue + iter-3 driver authorize 2026-05-23 18:30Z.
# Pattern: modeled on launch-tier-c-iter-2-driver-w1.sh; iter-3 re-executes 54 scenarios against P1+P2 fix-queue landed.

set -e

AGENT_ID="tier-c-iter-3-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md"
ITER2_BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md"
ITER2_RESULTS_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md"
ITER3_FIX_QUEUE_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-3-fix-queue-w1/fix-queue-results.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-iter-3-fix-queue-driver-authorize-settled-prep.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER2_BRIEF_FILE" "$ITER2_RESULTS_FILE" "$ITER3_FIX_QUEUE_RESULTS" "$CEO5_STAMP_FILE" "$LIVETEST_DIR/env.sh" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable (incl P1 LC-T21 _auth module)..."
.venv/bin/python -c "import argus.ctl._auth, sqlite3" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] P1 LC-T22 EXTENSION verification (tier-c-08 in chaos-at-end)..."
LAST_7_DAEMON_CHAOS=$(grep '^tier-c-' "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" | tail -7 | grep -cE "tier-c-(06|08|31|32|33|36|37)" || true)
[ "$LAST_7_DAEMON_CHAOS" -eq 7 ] || { echo "FAIL: P1 LC-T22 EXTENSION not applied; last 7 scenarios contain $LAST_7_DAEMON_CHAOS of 7 expected daemon-chaos" >&2; exit 1; }
echo "       P1 LC-T22 EXTENSION applied (last 7 = 06/08/31/32/33/36/37)"

echo "[1d/8] P2 cleanup() traps in 31/37..."
TRAPS_COUNT=$(grep -l "livetest-daemon-start.sh" "$LIVETEST_DIR/scenarios/tier-c/"tier-c-3{1,7}*-run.sh 2>/dev/null | wc -l)
[ "$TRAPS_COUNT" -eq 2 ] || { echo "FAIL: P2 cleanup traps in 31/37 not detected (got $TRAPS_COUNT of 2)" >&2; exit 1; }
echo "       P2 cleanup() traps present in 31 + 37"

echo "[1e/8] 54 scripts present..."
SCRIPT_COUNT=$(ls "$LIVETEST_DIR/scenarios/tier-c/"tier-c-*-run.sh 2>/dev/null | wc -l)
[ "$SCRIPT_COUNT" -eq 54 ] || { echo "FAIL: expected 54 scripts; got $SCRIPT_COUNT" >&2; exit 1; }

echo "[1f/8] P4 cross-pm-probe setup operational (env.sh sourced)..."
( source "$LIVETEST_DIR/env.sh" >/dev/null 2>&1 && python3 "$LIVETEST_DIR/bin/cross-pm-api-probe.py" setup > /dev/null 2>&1 ) || { echo "FAIL: P4 probe setup non-operational" >&2; exit 1; }

echo "[1g/8] Livetest commit 97716e8 (iter-3 fix-queue) present..."
( cd "$LIVETEST_DIR" && git log --oneline -10 | grep -q 97716e8 ) || { echo "FAIL: iter-3 fix-queue commit 97716e8 not in livetest repo" >&2; exit 1; }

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
You are tier-c-iter-3-driver-w1, a sonnet 4.6 WORKER (driver class). Parent: pm-argus.

Mission: re-execute Tier C 54 scenarios against iter-3 fix-queue LANDED state (P1 LC-T22 EXTENSION tier-c-08 at chaos-at-end + P2 cleanup() restart traps in 31/37). Target ≥33/42 raw + ≥86.8% excl-ENV. **Tier C SETTLED at this verdict if 4 auto-settle criteria met** (CEO PRE-AUTHORIZED 18:30Z); PM-Argus surfaces settled relay direct + Kyle Discord ack.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-driver-worker-brief.md

Brief structure: §0 iter-3 vs iter-2 delta · §1 pre-flight (8 checks) · §2 Aletheia bootstrap · §3 Phase B test-CEO disposition · §4 Phase C monitoring · §5 Phase D verdict matrix + iter-2 → iter-3 delta + 4 AUTO-SETTLE CRITERIA · §6 §13 surface with CEO PRE-AUTHORIZED settled path · §7 sealed disciplines · §8 timeline ~80min · §9 references.

CRITICAL inputs (read AS NEEDED):
  - Iter-2 driver brief (execution shape): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-2-driver-worker-brief.md
  - Iter-2 Phase D (baseline 28 PASS): /home/claude/Projects/kyle-projects/argus/tier-c-iter-2-driver-w1/tier-c-iter-2-results.md
  - Iter-3 fix-queue results: /home/claude/Projects/kyle-projects/argus/tier-c-iter-3-fix-queue-w1/fix-queue-results.md
  - CEO #5 STAMP iter-3 fix-queue + iter-3 driver auth + AUTO-SETTLE PRE-AUTHORIZED: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-iter-3-fix-queue-driver-authorize-settled-prep.md
  - PM-Argus iter-3 fix-queue §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-3-fix-queue-section-13-elevation-to-ceo.md
  - MANIFEST.txt (NEW with tier-c-08 at chaos-at-end): /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt
  - 54 scripts at: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-*-run.sh

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-3-driver-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture/log/print session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T21 (LANDED iter-1 P1): auth gates DB-validate; iter-3 MUST USE valid Aletheia key for argus-ctl calls (worker keyfile is canonical).

CRITICAL — LC-T22 + EXTENSION (LANDED iter-3 P1): execute scenarios in NEW manifest order (tier-c-08 now at chaos-at-end position 49).

CRITICAL — Iter-N §13 HYPOTHESES DOCTRINE n=4: if scenario FAIL has root cause different from prior iteration diagnosis, INVESTIGATE + document (do NOT force-fit hypothesis).

CRITICAL — Worker-self-applies banked doctrines DOCTRINE n=3 (CEO PROMOTED 18:30Z): cite + apply relevant doctrines from memory without prompting.

CRITICAL — Direct-execute fallback DOCTRINE (driver autonomy n=2): if test-CEO exits unexpectedly mid-chaos-batch, AUTONOMOUSLY restart daemon + run remaining scenarios DIRECTLY via bash.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+): send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

CRITICAL — CC TUI /compact render hang FLEET-WIDE (n=6+ candidate): /compact in input buffer hangs render layer; write state-doc THEN compact; expect render hang; OS-kill+respawn --resume if hang sustained.

AUTO-SETTLE 4 CRITERIA (Phase D check; per CEO PRE-AUTHORIZED 18:30Z):
1. PASS rate excl-ENV ≥86% (target 86.8% per projection)
2. Zero regressions (no iter-2-PASS → iter-3-FAIL transitions)
3. Zero CRITICAL findings sustained
4. ENV-LIMIT cluster (06/31/36/37) properly classified as Kyle-ack harness-gap

IF ALL MET: STATUS_REPORT to pm-argus = "iter-3 SETTLED-CANDIDATE; 4 criteria MET; PM-Argus settled relay direct to CEO + Kyle Discord ack".
IF ANY MISSED: STATUS_REPORT to pm-argus = "iter-3 ESCALATION REQUIRED; criterion <N> missed; <details>".
IF NEW CRITICAL: IMMEDIATE STATUS_REPORT with FINDING; PM-Argus authors emergency §13 elevation.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Brief §1 pre-flight (8 checks; fail-fast)
4. Brief §3 Phase B: test-CEO disposition + iter-3 directive
5. Phase B state-doc + STATUS_REPORT
6. Brief §4 Phase C: monitor execution (15-20min cadence; stall 15min)
7. Brief §5 Phase D: aggregate + iter-2 → iter-3 delta + AUTO-SETTLE CRITERIA CHECK
8. Brief §6 §13 STATUS_REPORT to pm-argus (with auto-settle decision OR escalation request)
9. Worker exits cleanly post-§13

Quality > velocity. ETA ~80min per brief §8.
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
