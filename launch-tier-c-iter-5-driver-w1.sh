#!/bin/bash
# Launch tier-c-iter-5-driver-w1 — sonnet 4.6 driver (final Tier C SETTLE candidate)
# Parent: pm-argus. Pre-authorized per CEO §13 STAMP iter-4 driver + iter-5 path A.

set -e

AGENT_ID="tier-c-iter-5-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-driver-worker-brief.md"
ITER4_BRIEF="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md"
ITER4_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-4-driver-w1/tier-c-iter-4-results.md"
ITER5_FIX_QUEUE_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-5-fix-queue-w1/fix-queue-results.md"
ITER5_FIX_QUEUE_ELEVATION="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-fix-queue-section-13-elevation-to-ceo.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER4_BRIEF" "$ITER4_RESULTS" "$ITER5_FIX_QUEUE_RESULTS" "$ITER5_FIX_QUEUE_ELEVATION"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable..."
.venv/bin/python -c "import argus.ctl._auth, argus.lifecycle.break_glass, sqlite3" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] Stale livetest-* key count (P9 teardown verification)..."
STALE=$(sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;")
echo "       stale count: $STALE (expect 0 post-cleanup; small from this driver's spawn OK)"

echo "[1d/8] Iter-5 fix-queue livetest commit 93be0cd present..."
( cd "$LIVETEST_DIR" && git log --oneline -5 | grep -q 93be0cd ) || { echo "FAIL: 93be0cd missing" >&2; exit 1; }

echo "[1e/8] coordinator Step 3b teardown present..."
grep -q "Step 3b" "$LIVETEST_DIR/bin/livetest-multi-coordinator.py" || { echo "FAIL: Step 3b not found" >&2; exit 1; }

echo "[1f/8] Daemon healthy..."
pgrep -f "orchestrator-daemon" > /dev/null || { echo "FAIL: daemon down" >&2; exit 1; }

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
echo "[6/8] Session: $SESSION_ID (sonnet 4.6)"

cat > "$PROMPT_FILE" <<'PROMPTEOF'
You are tier-c-iter-5-driver-w1, a sonnet 4.6 WORKER (driver class; final Tier C SETTLE candidate). Parent: pm-argus.

Mission: re-execute Tier C 54 scenarios against iter-5 fix-queue LANDED state. AUTO-SETTLE 5-criteria check at §13. If MET → Tier C SETTLES; PM-Argus settled relay direct + Kyle Discord ack.

Read brief (AUTHORITATIVE; concise):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-driver-worker-brief.md

Brief structure: §0 iter-5 deltas · §1 pre-flight (6 checks) · §2 standard execution (per iter-4 brief) · §3 Phase D + AUTO-SETTLE 5-criteria · §4 §13 surface with auto-settle decision · §5 sealed disciplines · §6 timeline ~20-40min · §7 references.

ITER-5 FIX-QUEUE LANDINGS:
- P9: teardown parity fix (livetest-multi-coordinator.py Step 3b revokes Aletheia keys); 99 stale keys cleaned
- P10: self-fixed by P9 (tier-c-32 sidecar-kill no separate fix)
- P11: tier-c-14 always-fresh BGT (revoke→mint→re-read)
- All iter-1-iter-4 fix-queue landings preserved

CRITICAL inputs:
  - Iter-4 driver brief (execution shape): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-worker-brief.md
  - Iter-4 Phase D (baseline 27 PASS): /home/claude/Projects/kyle-projects/argus/tier-c-iter-4-driver-w1/tier-c-iter-4-results.md
  - Iter-5 fix-queue results: /home/claude/Projects/kyle-projects/argus/tier-c-iter-5-fix-queue-w1/fix-queue-results.md
  - PM-Argus iter-5 fix-queue §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-fix-queue-section-13-elevation-to-ceo.md
  - MANIFEST: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt

CRITICAL — LC-T14: ~/.aletheia/keys/tier-c-iter-5-driver-w1.key → claim(key=<content>). A5 SEALED.

CRITICAL — ALL banked DOCTRINEs apply per worker-self-applies DOCTRINE n=7:
LC-T1, LC-T21 (use), LC-T22 + EXTENSION, LC-T28 DOCTRINE n=3, LC-T32 DOCTRINE n=2 (revert-prove for shared infrastructure), LC-T33 (PM projections over-optimistic; driver should self-check its own projection), LC-T34 (teardown parity; verify post-driver), iter-N §13 HYPOTHESES DOCTRINE n=10+, driver autonomy DOCTRINE n=3, PARENT-class IDLE-only n=4, CC TUI /compact render hang workaround, sonnet velocity DOCTRINE n=9, PM commit -o flag, worker post-§13 explicit-exit.

CRITICAL — AUTO-SETTLE 5 criteria (CEO §5 carry-forward + criterion-5):
1. PASS rate excl-ENV (06/08/31/36/37 — 5 scenarios) ≥86%
2. Zero regressions (iter-4-PASS → iter-5-FAIL)
3. Zero CRITICAL findings sustained
4. ENV cluster (06/08/31/36/37) classified
5. Investigation root-cause documented for any miss

LC-T33 down-side adjustment applies: naive 91.9% → realistic 80-87%. AUTO-SETTLE achievable but not guaranteed.

IF ALL MET → STATUS_REPORT: "iter-5 SETTLED-CANDIDATE; all 5 criteria MET; ready for PM-Argus settled relay direct + Kyle Discord ack per CEO §6 carry-forward."
IF ANY MISSED → STATUS_REPORT: "iter-5 ESCALATION REQUIRED; criterion <N> missed; root-cause: <details>."
IF NEW CRITICAL → IMMEDIATE STATUS_REPORT; emergency §13 elevation.

Sequence: 1. Aletheia bootstrap → 2. Bootstrap-ack STATUS_REPORT → 3. Pre-flight → 4. Phase B (test-CEO + iter-5 directive) → 5. Phase C → 6. Phase D + AUTO-SETTLE check → 7. §13 STATUS_REPORT → 8. Exit cleanly.

Quality > velocity. ETA ~20-40min per brief §6.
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
