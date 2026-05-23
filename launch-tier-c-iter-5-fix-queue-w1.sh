#!/bin/bash
# Launch tier-c-iter-5-fix-queue-w1 — sonnet 4.6 PR-A class worker
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-4 driver + iter-5 fix-queue auth + AMENDMENT 20:15Z (skip investigation).

set -e

AGENT_ID="tier-c-iter-5-fix-queue-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-fix-queue-worker-brief.md"
ITER4_RESULTS="/home/claude/Projects/kyle-projects/argus/tier-c-iter-4-driver-w1/tier-c-iter-4-results.md"
ITER4_ELEVATION="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-section-13-elevation-to-ceo.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-4-driver-iter-5-investigation-authorize.md"
ITER4_SUMMARY="/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ITER-4-SUMMARY.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER4_RESULTS" "$ITER4_ELEVATION" "$CEO5_STAMP_FILE" "$ITER4_SUMMARY" "$LIVETEST_DIR/bin/livetest-multi-spawn.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable..."
.venv/bin/python -c "import sqlite3, argus.ctl._auth" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] Aletheia DB readable + stale livetest-* key count..."
STALE_COUNT=$(sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0;" 2>/dev/null || echo 0)
echo "       stale livetest-* keys: $STALE_COUNT (P9 cleanup target)"

echo "[1d/8] Driver ADDENDUM root cause documented in ITER-4-SUMMARY..."
grep -q "F-P5\|name-collision\|wrong.*DB\|stale.*keys" "$ITER4_SUMMARY" 2>/dev/null || { echo "WARN: ITER-4-SUMMARY may not have root-cause docs; proceed with caution" >&2; }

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
You are tier-c-iter-5-fix-queue-w1, a sonnet 4.6 PR-A class WORKER. Parent: pm-argus.

Mission: land iter-5 P9+P10+P11 fix-queue. Root cause IDENTIFIED by iter-4 driver §13 ADDENDUM. CEO #5 §13 STAMP iter-4 + iter-5 Path A + AMENDMENT (20:15Z): skip investigation; direct fix-queue.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-5-fix-queue-worker-brief.md

Brief structure: §0 ROOT CAUSE (driver-identified) · §1 Aletheia bootstrap · §2 pre-flight (7 checks) · §3 P9 regression cluster fix (PRIMARY; revert-prove REQUIRED per LC-T32) · §4 P10 tier-c-32 sidecar-kill · §5 P11 tier-c-14 P6 side-effect verify · §6 commit + smoke-PASS · §7 §13 surface · §8 sealed disciplines · §9 timeline ~20-45min · §10 iter-5 driver handoff.

CRITICAL inputs:
  - Iter-4 driver Phase D (root cause source): /home/claude/Projects/kyle-projects/argus/tier-c-iter-4-driver-w1/tier-c-iter-4-results.md
  - PM-Argus iter-4 §13 elevation: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-4-driver-section-13-elevation-to-ceo.md
  - Driver ADDENDUM (F-P5 root cause): /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/ITER-4-SUMMARY.md §F-P5
  - CEO #5 STAMP iter-4 + iter-5 auth: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-4-driver-iter-5-investigation-authorize.md
  - P5 target: /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh
  - P10 target: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-32-chaos-sidecar-sigkill-mid-heartbeat-run.sh
  - P11 target: /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-14-break-glass-rotation-old-token-rejection-run.sh + argus d81cceb diff

CRITICAL — LC-T14: ~/.aletheia/keys/tier-c-iter-5-fix-queue-w1.key content → claim(key=<content>). A5 SEALED.

CRITICAL — LC-T1, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), LC-T28 DOCTRINE n=3, **LC-T32 CANDIDATE n=1 (THIS BRIEF directly applies — P9 revert-prove REQUIRED per shared-infrastructure discipline)**, iter-N §13 HYPOTHESES DOCTRINE n=9+, worker-self-applies DOCTRINE n=6, PM commit -o flag, worker post-§13 explicit-exit, sqlite NULL-distinct (P11 may apply).

CRITICAL — P9 revert-prove REQUIRED (LC-T32 application; shared infrastructure):
1. Apply P9 fix
2. Run tier-c-02 manually → expect PASS
3. Document in REVERT-PROVE-P9.md
4. (Stretch: temporarily revert one of the two P9 sub-fixes; verify regression returns; restore)

CRITICAL — iter-N §13 HYPOTHESES n=9+: if P10 or P11 root cause turns out different from brief diagnosis, INVESTIGATE + document (do NOT force-fit). LC-T28 (cascade-unmask) + LC-T32 (fix-introduces) pair behavior likely.

Sequence:
1. Aletheia bootstrap
2. Bootstrap-ack STATUS_REPORT
3. Pre-flight (7 checks)
4. P9 fix (PRIMARY): cleanup SQL + P5 query-correction + teardown Aletheia key revocation + revert-prove
5. P10 fix: tier-c-32 sidecar-kill mechanism
6. P11 fix: tier-c-14 verify
7. Commit (-o flag) + smoke-PASS forward (regression scenarios + P10 + P11)
8. §13 STATUS_REPORT to pm-argus + write fix-queue-results.md
9. Worker exits cleanly post-§13

Quality > velocity. ETA ~20-45min per brief §9. LC-T33 down-side adjustment applies to projection.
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
