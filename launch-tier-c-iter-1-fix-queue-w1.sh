#!/bin/bash
# Launch tier-c-iter-1-fix-queue-w1 — sonnet 4.6 PR-A class worker (fix-queue)
# Parent: pm-argus. Authorization: CEO #5 §13 STAMP iter-1 + Path A iter-2 authorize 2026-05-23 17:00Z.
# Pattern: modeled on launch-tier-c-iter-1-driver-w1.sh; PR-A fix scope (P1-P4).

set -e

AGENT_ID="tier-c-iter-1-fix-queue-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-fix-queue-worker-brief.md"
ITER1_RESULTS_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md"
CEO5_STAMP_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md"
ITER4_ELEVATION_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-iter-4-section-13-elevation-to-ceo.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$ITER1_RESULTS_FILE" "$CEO5_STAMP_FILE" "$ITER4_ELEVATION_FILE" "$LIVETEST_DIR/env.sh" "$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt" "$LIVETEST_DIR/bin/cross-pm-api-probe.py"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Worker Python deps importable..."
.venv/bin/python -c "import argus.ctl.claim_session, argus.claim.manager, argus.db, sqlite3, pathlib" || { echo "FAIL: import gate" >&2; exit 1; }

echo "[1c/8] Aletheia DB readable + has non-revoked keys (P1 dep)..."
KEY_COUNT=$(sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE revoked=0;")
[ "$KEY_COUNT" -gt 0 ] || { echo "FAIL: aletheia.db unreadable or no keys" >&2; exit 1; }
echo "       aletheia.db OK ($KEY_COUNT non-revoked keys)"

echo "[1d/8] argus-ctl 4 target subcommands installed..."
for cmd in claim-session release-session rotate-break-glass force-release-primary; do
    argus-ctl "$cmd" --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl $cmd missing" >&2; exit 1; }
done

echo "[1e/8] LC-T21 inversion gate: NO existing auth-key infra (green-field)..."
if grep -rn "LIVETEST_ALETHEIA_KEY\|verify_aletheia_key\|AuthKeyError" /home/claude/Projects/kyle-projects/argus/argus/ctl/ 2>/dev/null | grep -v __pycache__ | head -5; then
    echo "WARN: existing auth-key infra found (above) — fix may need different shape" >&2
fi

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
You are tier-c-iter-1-fix-queue-w1, a sonnet 4.6 PR-A class WORKER (fix-queue). Parent: pm-argus.

Mission: land Tier C iter-1 fix-queue P1-P4 + revert-prove smoke-PASS. SECURITY GATE (a) F-CRITICAL-1 zero-key auth gap is P1. CEO #5 §13 STAMP iter-1 + Path A iter-2 authorized (sequential fix-then-iter-2).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-fix-queue-worker-brief.md

Brief structure: §0 identity + Aletheia bootstrap · §1 pre-flight (10 checks; fail-fast) · §2 P1 LC-T21 zero-key auth gate · §3 P2 LC-T22 chaos-ordering · §4 P3 F-iter4-1 carryover · §5 P4 cross-pm-probe setup fix · §6 revert-prove smoke-PASS · §7 PR-A commit authority · §8 §13 surface · §9 sealed disciplines · §10 timeline ~2-3hr · §11 iter-2 handoff.

CRITICAL inputs (read AS NEEDED):
  - Iter-1 results (FINDINGs source): /home/claude/Projects/kyle-projects/argus/tier-c-iter-1-driver-w1/tier-c-iter-1-results.md
  - CEO #5 §13 STAMP: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md
  - Iter-4 §13 elevation (F-iter4-1 carryover spec): /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-iter-4-section-13-elevation-to-ceo.md §3.3
  - argus/ctl/claim_session.py (P1 wire target; ~78 LoC reference)
  - aletheia.db keys schema: sqlite3 ~/.aletheia/data/aletheia.db ".schema keys"

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-1-fix-queue-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture/log/print session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes. Shape-only metadata throughout.

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — LC-T21 (NEW THIS BRIEF): auth gates DB-validate; SECURITY gate (a) F-CRITICAL-1. Do NOT log key bytes anywhere; error messages shape-only.

CRITICAL — LC-T22 (NEW THIS BRIEF): chaos-at-end ordering for MANIFEST.txt re-order.

CRITICAL — Revert-prove discipline (per feedback_proxy_assertion_reviewer_side_code_trace_load_bearing): P1 fix MUST revert-prove (temporarily disable; verify tier-c-51 returns to FINDING; restore; verify PASS). Document in tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md.

CRITICAL — PM commit -o flag ALWAYS (per feedback_pm_commit_always_use_dash_o_flag): use `git commit -o <paths>` with explicit fix-queue artifact paths. NEVER bare `git add + commit`.

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+): send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

PR-A class commit authority: worker has DIRECT commit authority for fix-queue artifacts. Suggested template in brief §7.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §2 P1: LC-T21 zero-key auth gate — NEW _auth.py module + wire 4 subcommands + AuthKeyError → EXIT_AUTH_DENIED=4
5. Brief §3 P2: LC-T22 chaos-ordering — MANIFEST.txt re-order; chaos scenarios (06, 31, 32, 33, 36, 37) to END
6. Brief §4 P3: F-iter4-1 carryover — xxd hex encoding for LIVETEST_BREAK_GLASS_TOKEN
7. Brief §5 P4: cross-pm-api-probe.py setup traceback debug
8. Brief §6 revert-prove smoke-PASS gate (forward + P1 revert-prove)
9. Brief §7 PR-A commit (path-restricted -o flag)
10. Brief §8 §13 STATUS_REPORT to pm-argus + write fix-queue-results.md
11. Worker exits cleanly post-§13

Banked workarounds:
- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback to pm-argus
- PARENT-class explicit-Enter (if spawning sub-helpers)

Quality > velocity. ETA ~2-3hr per brief §10.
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
