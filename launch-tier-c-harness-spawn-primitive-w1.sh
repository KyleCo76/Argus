#!/bin/bash
# Launch tier-c-harness-spawn-primitive-w1 — Tier C Wave-1 §2.1.1 multi-spawn primitive
# Parent: pm-argus. CEO #4 §13 STAMP authorized.
# Class: implementation (sonnet 4.6, 200k ctx); ~30-60min wall-clock.

set -e

AGENT_ID="tier-c-harness-spawn-primitive-w1"
ROLE="WORKER"
PARENT="pm-argus"
WORKDIR="/home/claude/Projects/kyle-projects/argus/${AGENT_ID}"
KEY_FILE="$HOME/.aletheia/keys/${AGENT_ID}.key"
BRIEF_FILE="${WORKDIR}/brief.md"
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
    "/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md" \
    "/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md" \
    "/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh" \
    "/home/claude/Projects/argus-v2-livetest/bin/livetest-aletheia-init.sh" \
    "/home/claude/Projects/argus-v2-livetest/env.sh" \
; do
    [ -f "$src" ] || { echo "FAIL: missing source: $src" >&2; exit 1; }
done

echo "[1b/8] Required binaries (tmux, orchestrator-ctl, python3)..."
command -v tmux >/dev/null || { echo "FAIL: tmux missing" >&2; exit 1; }
command -v orchestrator-ctl >/dev/null || { echo "FAIL: orchestrator-ctl missing" >&2; exit 1; }
command -v python3 >/dev/null || { echo "FAIL: python3 missing" >&2; exit 1; }

mkdir -p "$WORKDIR" "$WORKDIR/.remember/logs"
[ -f "$KEY_FILE" ] || { echo "FAIL: key missing: $KEY_FILE (PM-Argus key mint required)" >&2; exit 1; }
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
You are tier-c-harness-spawn-primitive-w1, a sonnet implementation worker. Parent: pm-argus.

Tier C Wave-1 §2.1.1: AUTHOR /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh — multi-session spawn primitive (single-child spawn invocation; coordinator-friendly stdout contract). Reference template: livetest-ceo-launch.sh (single-spawn; multi-spawn generalizes args+keypath+window). Class: implementation; ETA ~30-60min.

Read brief in full (AUTHORITATIVE):
  /home/claude/Projects/kyle-projects/argus/tier-c-harness-spawn-primitive-w1/brief.md

CRITICAL — LC-T14 DOCTRINE: Read keyfile content at ~/.aletheia/keys/tier-c-harness-spawn-primitive-w1.key and pass content as `claim(key=<content>)`. NEVER pass file path as key. NEVER quote key bytes in ANY comm surface.

CRITICAL — A5 SEALED: NEVER echo/log/capture Aletheia keyfile bytes/hex/token-bytes anywhere in script output, log, or stderr (the script you WRITE must also obey this; truncated `${TOKEN:0:8}...` preview is fine per livetest-ceo-launch.sh precedent).

CRITICAL — LC-T1: ABSOLUTE paths throughout the script you write (no relative `cd`; all paths absolute).

CRITICAL — LC-T16 STDOUT CONTRACT: your script's stdout JSON shape MUST match brief §1.8 EXACTLY — it is consumed by §2.1.2 coordinator (Wave 2 worker) without re-parsing tolerance. Shape:
  {"name":"<name>","agent_id":"<name>","window":"livetest:<name>","tmux_target":"livetest:<name>","pid":<pid>,"parent_id":"<parent or null>"}

CRITICAL — PARENT-class doctrine (Kyle 04:50+Z): your script's spawn MUST embed explicit-Enter discipline — Claude TUIs cannot self-fire queued prompts. The script you write MUST send Enter explicitly post-spawn (banked `feedback_agent_cannot_self_progress_explicit_enter_required`).

CRITICAL — Triple-Enter dialog dismiss (banked 2026-05-20): your script MUST dispatch THREE Enters at +5s, +10s, +15s post-tmux-new-window to dismiss BOTH channels-flag dialog AND settings.json TodoWrite-hook warning (supersedes double-Enter pattern).

CRITICAL — SCOPE BOUNDARY: implementation = livetest-multi-spawn.sh ONLY.
- Do NOT author coordinator.py (§2.1.2 Wave 2 worker scope)
- Do NOT author chaos toolkit, smoke-verify, cross-PM probe, or docs
- Do NOT modify livetest-ceo-launch.sh (reference only)
- Do NOT modify daemon code (§2.1.3 worker scope)
- Do NOT execute against live daemon (Strategy 1; no fixture-runs)
- Do NOT spawn child agents

Sequence:
1. Aletheia bootstrap (content-claim per LC-T14; entry_scope=pm-argus)
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min
3. Read brief.md fully + read livetest-ceo-launch.sh + livetest-aletheia-init.sh as reference templates
4. Implementation per brief §1 (functional reqs 1-9): args; keymint; tmux window boot; claude launch; triple-Enter; PARENT-class explicit-Enter; token-mint; stdout JSON contract; safety guards
5. Author TEST-EXERCISES.md in workdir per brief §2 (operator-validation procedures; NOT pytest)
6. Pre-CI gates:
   - `bash -n /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` (syntax check; no exec)
   - shellcheck if available (informational; not blocking)
   - mode 0755 verification
7. Commit per brief §8 (-o flag MANDATORY; cd to /home/claude/Projects/argus-v2-livetest/; absolute paths):
   `cd /home/claude/Projects/argus-v2-livetest && git add bin/livetest-multi-spawn.sh && git commit -o bin/livetest-multi-spawn.sh -m "feat(tier-c/harness/w1): livetest-multi-spawn.sh — multi-session spawn primitive (§2.1.1 PR-A)"`
8. §13 STATUS_REPORT to pm-argus per brief §6 (Hermes primary; L0 file-pointer fallback if daemon stall)
9. After trace_id confirmed, `exit` clean (banked worker post-§13 lingering doctrine)

Anti-patterns (DO NOT):
- key bytes/hex/token-bytes in script output, log, or stderr (yours OR what your script generates)
- Relative paths in script (LC-T1)
- Stdout JSON shape divergence from brief §1.8 (LC-T16; coordinator parses without retry tolerance)
- Skip PARENT-class explicit-Enter (Claude TUIs cannot self-fire queued prompts)
- Skip triple-Enter (banked 2026-05-20 dialog dismiss)
- git add -A or git add . (sealed -o paths)
- pytest or fixtures (Strategy 1 dual-prong sealed)
- --no-verify
- Execute the script against live daemon (no fixture-runs; document operator procedures only)

Strategy 1 dual-prong: bash -n syntax check only; no fixture-runs against daemon. Quality > velocity.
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
