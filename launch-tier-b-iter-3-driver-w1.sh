#!/bin/bash
# Launch tier-b-iter-3-driver-w1 — Tier B iter-3 driver (sonnet)
# Parent: pm-argus. Authorization: CEO #4 §13 STAMP DRAFT-4 + iter-3 dispatch 2026-05-22 ~05:05Z.

set -e

AGENT_ID="tier-b-iter-3-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-3-driver-worker-brief.md"
DRAFT4_FILE="/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-4.md"
STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-4-iter-3-authorize.md"
ITER1_RESULTS="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md"
CLI_SURFACE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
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
    "$DRAFT4_FILE" \
    "$STAMP_FILE" \
    "$ITER1_RESULTS" \
    "$CLI_SURFACE" \
    "$LIVETEST_DIR/CLAUDE.md" \
    "$LIVETEST_DIR/LAUNCH-FLOW.md" \
    "$LIVETEST_DIR/env.sh" \
    "$LIVETEST_DIR/bin/livetest-ceo-launch.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Python stdlib import smoke..."
.venv/bin/python -c "import json, pathlib, subprocess, re, datetime; print('OK')" || { echo "FAIL: stdlib import smoke" >&2; exit 1; }

echo "[1c/8] Tooling on PATH + PR-A 991ac2f present..."
which argus-ctl orchestrator-ctl tmux > /dev/null || { echo "FAIL: missing argus-ctl/orchestrator-ctl/tmux" >&2; exit 1; }
grep -q "get_db" /home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/__init__.py || { echo "FAIL: PR-A 991ac2f get_db prime not in installed argus-ctl binary" >&2; exit 1; }
echo "       PR-A 991ac2f get_db prime verified in installed binary"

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
You are tier-b-iter-3-driver-w1, a sonnet worker. Parent: pm-argus.

Mission: re-execute Tier B Argus surface testing suite against DRAFT-3 (43 scenarios; iter-1 CRITICAL-2 absorbed; CRITICAL-1 already FIXED at PR-A 991ac2f). Use one-script-per-scenario bash format (INFRA-1 fix from iter-1).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-iter-3-driver-worker-brief.md

Brief structure:
  §0  Identity + scope (CRITICAL context from iter-1)
  §1  Pre-flight (9 fail-fast checks)
  §2  Phase A: scenario file updates per DRAFT-3 (§2.0 mapping + deletions + reframes)
  §3  Phase B: one-script-per-scenario bash format + test-CEO launch
  §4  Phase C: monitor test-CEO execution
  §5  Phase D: aggregate iter-3 results
  §6  §13 surface protocol
  §7  Sealed disciplines reinforcement
  §10 Timeline ~2.5-5.5hr total

CRITICAL inputs (read AS NEEDED):
  - DRAFT-3 scenario suite (43 scenarios): /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-4.md (HEAD b68de96)
  - **§2.0 mapping table** (DRAFT-3 §2.0): canonical DRAFT-2→DRAFT-3 CLI flag corrections; **read FIRST per PM-Hermes LC-T9 §3.1 caveat**
  - CLI surface capture (#8 ground truth): /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt
  - Iter-1 results doc: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md (full iter-1 verdict matrix)
  - CEO §13 STAMP: /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-4-iter-3-authorize.md

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-b-iter-3-driver-w1.key and pass content as `claim(key=<content>)`. NEVER pass file path. NEVER quote key bytes in any comm surface.

CRITICAL — A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex in evidence; shape-only verification.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — INFRA-1 fix mandate: one-script-per-scenario bash format. NO batch-bash loops. Each scenario = one bash invocation = one journal checkpoint. Test-CEO can compact between scenarios cleanly.

CRITICAL — §2.0 mapping table read FIRST (PM-Hermes LC-T9 §3.1 caveat). The verbatim §2.1 scenario prose retains DRAFT-2 commands; §2.0 is canonical interpretation layer. Every scenario step's command invocation MUST be interpreted via §2.0 before execution.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=3): send `exit` send-keys to own pane after §13 STATUS_REPORT confirmed.

CRITICAL — Architectural pins (carried over from DRAFT-2 STAMP; verified in DRAFT-3):
  - §2.7.3 read/write asymmetric peer-tier model (WRITE per-CEO partition; READ global visibility)
  - §2.6.8 session_key Possibility 1 (daemon-process-local lifecycle; pre-restart keys → L0 REJECT)

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes-then-L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (9 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §2 Phase A: scenario file updates per DRAFT-3 (delete tier-b-31; reframe tier-b-04/07/27; apply §2.0 mapping to all §2.1 scenario step-1 commands)
5. Phase A complete → state-doc to comms/2026-05-22-tier-b-iter-3-driver-w1-phase-a-complete.md + STATUS_REPORT
6. Brief §3 Phase B: one-script-per-scenario bash authoring + test-CEO disposition (re-use vs fresh spawn; if PRESENT + idle + healthy ctx <60%, RE-USE; else fresh spawn)
7. Phase B complete → state-doc + STATUS_REPORT
8. Brief §4 Phase C: monitor test-CEO execution (cadence 15-20min; stall threshold 15min); per-scenario verdict tracking via results/ files
9. Brief §5 Phase D: aggregate to comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md (modeled on iter-1 results doc structure)
10. §13 STATUS_REPORT to pm-argus (file-pointer; ≤200 chars Hermes payload; L0-fallback as needed)
11. Worker exits cleanly post-§13

Banked workarounds:
- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback (#SEND-KEYS pm-argus ...; Read <comms-path>) — proven n=20+ this session
- Test-CEO settings dialog post-launch: triple-Enter (5s+5s+5s) dismiss pattern
- livetest-ceo re-use vs fresh spawn: evaluate ctx + idle-state at Phase B start

Quality > velocity. Iter-2 ETA ~2.5-5.5hr per brief §10.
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
