#!/bin/bash
# Launch tier-c-iter-1-driver-w1 — sonnet WORKER (driver class)
# Parent: pm-argus. Authorization: CEO #5 §13 retrospective + iter-1 dispatch auth 2026-05-23 14:50Z.
# Pattern: modeled on launch-tier-b-iter-4-driver-w1.sh (banked).

set -e

AGENT_ID="tier-c-iter-1-driver-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md"
DRAFT1_FILE="/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md"
CEO5_AUTH_FILE="/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md"
DISCOVERY_FILE="/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md"
LIVETEST_DIR="/home/claude/Projects/argus-v2-livetest"
SESSION_FILE="$HOME/.${AGENT_ID}-session-id"
PROMPT_FILE="/tmp/${AGENT_ID}-initial-prompt.txt"
SIDECAR_DATA_DIR="/run/hermes/${AGENT_ID}"
TMUX_SESSION="claude"
TMUX_WINDOW="$AGENT_ID"

echo "=== ${AGENT_ID} launch ==="
cd /home/claude/Projects/kyle-projects/argus

echo "[1a/8] Pre-flight: source files exist..."
for src in "$BRIEF_FILE" "$DRAFT1_FILE" "$CEO5_AUTH_FILE" "$DISCOVERY_FILE" "$LIVETEST_DIR/CLAUDE.md" "$LIVETEST_DIR/MULTI-SESSION-HARNESS.md" "$LIVETEST_DIR/env.sh" "$LIVETEST_DIR/bin/livetest-ceo-launch.sh"; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Tier C harness deliverables (5 binaries) executable..."
for bin in livetest-multi-spawn.sh livetest-multi-coordinator.py chaos-inject.sh cross-pm-api-probe.py verify_multi_session_harness.sh; do
    [ -x "$LIVETEST_DIR/bin/$bin" ] || { echo "FAIL: harness binary not executable: $bin" >&2; exit 1; }
done

echo "[1c/8] 4 coordinator fixes verified at source (livetest 643ec99)..."
grep -q "json.loads" "$LIVETEST_DIR/bin/livetest-multi-coordinator.py" || { echo "FAIL: Option A' JSON-parse missing" >&2; exit 1; }
grep -q "max_workers=1" "$LIVETEST_DIR/bin/livetest-multi-coordinator.py" || { echo "FAIL: Option B serialize missing" >&2; exit 1; }
grep -q "pkill" "$LIVETEST_DIR/bin/livetest-multi-coordinator.py" || { echo "FAIL: Option B' teardown-pkill missing" >&2; exit 1; }
grep -q "timeout-s 300" "$LIVETEST_DIR/bin/verify_multi_session_harness.sh" || { echo "FAIL: Option A timeout 300s missing" >&2; exit 1; }

echo "[1d/8] Tier B PR-A landings (argus-ctl subcommands)..."
which argus-ctl orchestrator-ctl tmux > /dev/null || { echo "FAIL: missing argus-ctl/orchestrator-ctl/tmux" >&2; exit 1; }
argus-ctl acquire-primary --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl acquire-primary not installed" >&2; exit 1; }
argus-ctl mint-break-glass --help > /dev/null 2>&1 || { echo "FAIL: argus-ctl mint-break-glass not installed" >&2; exit 1; }
echo "       harness deliverables + 4 fixes + PR-A landings verified"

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
You are tier-c-iter-1-driver-w1, a sonnet WORKER (driver class). Parent: pm-argus.

Mission: execute Tier C iter-1 against the LANDED multi-session harness (smoke-PASS PASS confirmed 14:30:41Z; n10_stress validates EXISTING-CAP-OK runtime). Full §2.2-§2.9 scope (48-52 scenarios; II.7 cleared so §2.9 in-scope). Target ~30-40 PASS. One-script-per-scenario bash format (INFRA-1 sustained).

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md

Brief structure: §0 identity + Tier B→C delta · §1 pre-flight (10 checks) · §2 Phase A scenario authoring · §3 Phase B test-CEO disposition + directive · §4 Phase C monitoring · §5 Phase D aggregate · §6 §13 surface · §7 sealed disciplines · §8 timeline ~3-5hr · §9 settled-or-iter-2 gate.

CRITICAL inputs (read AS NEEDED):
  - DRAFT-1: /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md (1080 LoC; §2.0 mapping table; §2.4.7 + §2.6.1 STAMP-extension + §2.6.2 from CEO Decision-4 mini-update folded b84fa9c)
  - CEO #5 §13 retrospective + iter-1 auth: /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo5-section-13-retrospective-smoke-pass-iter-1-authorize.md
  - Discovery verdict: /home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md (EXISTING-CAP-OK; §8 caveats; HARNESS INVARIANT: distinct agent_id per concurrent session)
  - Multi-session harness docs: /home/claude/Projects/argus-v2-livetest/MULTI-SESSION-HARNESS.md (operator + worker reference)
  - Tier B iter-3/iter-4 results docs (Phase D verdict-matrix template precedent)

CRITICAL — LC-T14 DOCTRINE: read keyfile content at ~/.aletheia/keys/tier-c-iter-1-driver-w1.key and pass content as claim(key=<content>). NEVER pass file path. NEVER quote key bytes.

CRITICAL — A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex; shape-only verification (id + timestamps + file mode + RC).

CRITICAL — LC-T1: ABSOLUTE paths throughout.

CRITICAL — INFRA-1 mandate: one-script-per-scenario bash format. NO batch-bash loops. Target ~48-52 scripts at $LIVETEST_DIR/scenarios/tier-c/.

CRITICAL — §2.0 mapping table read FIRST (DRAFT-1 §2.0): canonical mappings carried forward from DRAFT-2 → DRAFT-3 → DRAFT-5; every scenario step's CLI command MUST be interpreted via §2.0 before execution.

CRITICAL — §2.4.7 + §2.6.1 + §2.6.2 (CEO #4 Decision-4 mini-update folded): claim-by-non-claimant-same-scope silent-idempotency is DESIGN (parallel to release-session F-iter3-1 pin); auth-gate boundary is SCOPE-KEY not per-operation caller-identity. Cross-ref `feedback_argus_cli_silent_idempotency_contract`.

CRITICAL — Harness invariant (per DISCOVERY-VERDICT §2 + §5): distinct agent_id per concurrent session (already enforced by spawn-primitive). For §2.7 N=10 concurrency stress, harness produces unique names smoke-pm-1..smoke-pm-10 OR tier-c-test-N — preserve this discipline.

CRITICAL — 4 coordinator fixes are LOAD-BEARING (livetest 643ec99): JSON-parse polling + serialize spawn (max_workers=1) + pkill teardown + 300s timeout. DO NOT revert. If any scenario surfaces coordinator-level finding, escalate to PM-Argus (not direct-fix).

CRITICAL — Worker post-§13 explicit-exit (DOCTRINE n=8+): send `exit` send-keys to own pane after §13 STATUS_REPORT trace_id confirmed.

Sequence:
1. Aletheia bootstrap (LC-T14 content-claim; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min (Hermes; L0-fallback if daemon send_message stalled)
3. Brief §1 pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)
4. Brief §2 Phase A: scenario authoring (~48-52 bash scripts at $LIVETEST_DIR/scenarios/tier-c/) + MANIFEST.txt
5. Phase A state-doc + STATUS_REPORT
6. Brief §3 Phase B: test-CEO disposition (RE-USE if present+healthy+idle; else fresh-spawn via livetest-ceo-launch.sh); iter-1 directive send
7. Phase B state-doc + STATUS_REPORT
8. Brief §4 Phase C: monitor execution (cadence 15-20min; stall threshold 15min)
9. Brief §5 Phase D: aggregate results doc (~30-40 PASS target across 48-52 scenarios)
10. §6 §13 STATUS_REPORT to pm-argus
11. Worker exits cleanly post-§13

Banked workarounds:
- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback — proven n=30+
- Test-CEO settings dialog: triple-Enter (5s+5s+5s) dismiss pattern
- livetest-ceo re-use vs fresh spawn: evaluate ctx + idle-state at Phase B start
- Multi-session harness pkill cleanup: coordinator teardown step 2b kills orphan sidecars (Option B')
- PARENT-class explicit-Enter post-spawn (for nested test-PM/test-TL spawns via harness)

Quality > velocity. ETA ~3-5hr per brief §8.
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
