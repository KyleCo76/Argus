# Worker Brief — Tier C Harness §2.1.1 Multi-Spawn Primitive (W1)

**Worker ID:** `tier-c-harness-spawn-primitive-w1`
**Class:** Implementation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 30–60min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.1 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Reference template:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh` (single-spawn precedent; multi-spawn generalizes this)

---

## §0 — Scope

Author `livetest-multi-spawn.sh` — a shell script that spawns one nested test-PM / test-TL / peer-CEO Claude TUI session against the livetest daemon. The Python coordinator (`livetest-multi-coordinator.py`, §2.1.2 Wave 2) will fan this out to N children in parallel.

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh` (executable; mode 0755)

## §1 — Functional requirements

1. **Args (positional or flags; pick whichever is cleaner with `getopts` or arg-parse pattern):**
   - `--role <test-pm|test-tl|peer-ceo>` (required; affects orchestrator-ctl spawn role)
   - `--name <unique-window-name>` (required; tmux window name; must be unique within `livetest` tmux session)
   - `--parent-id <agent-id>` (optional; null/omitted for peer-CEOs; defaults to test-ceo for test-pm/test-tl)
   - `--scope <aletheia-scope>` (optional; defaults to derive from role + name; pm-argus-style scope keys; see §3 for Aletheia mint pattern)

2. **Aletheia keyfile mint:**
   - Path: `~/.aletheia-livetest/keys/<name>.key` (NOTE: livetest-specific keys dir; mode 0400; create parent dir if missing).
   - **A5 SEALED:** NEVER echo/log/capture keyfile bytes/hex anywhere in script output, log, or stderr.

3. **Tmux window boot:**
   - Use single `livetest` tmux session as parent (create if not exists via `tmux has-session -t livetest || tmux new-session -d -s livetest -n placeholder`).
   - Create new window: `tmux new-window -t livetest -n <name> -c $LIVETEST_DIR`.
   - **Counter-test:** if window `livetest:<name>` already exists, REJECT with RC=2 + clear stderr (no orphan-window race).

4. **Claude CC TUI launch in the new window:**
   - Command: `bash --login -c "source $LIVETEST_DIR/env.sh && exec claude --dangerously-load-development-channels server:hermes --model sonnet"`
   - Use `tmux send-keys -t livetest:<name>` to deliver the launch command.

5. **Triple-Enter dialog dismiss** (banked `feedback_launch_triple_enter_settings_dialog` 2026-05-20):
   - After tmux new-window + launch command sent, send Enter at +5s, +10s, +15s to dismiss BOTH channels-flag dialog AND new settings.json TodoWrite-hook warning. NEVER skip — sidecar token TTL expires at 60s.

6. **PARENT-class explicit-Enter mandate** (banked `feedback_agent_cannot_self_progress_explicit_enter_required` Kyle 04:50+Z):
   - After Claude has bootstrapped (use `sleep 25` matching livetest-ceo-launch.sh precedent), send the spawn-prompt via `tmux send-keys`.
   - The send-keys MUST end with `Enter` keystroke (typing the prompt does NOT auto-fire; must explicitly press Enter).
   - **Critical:** if spawn-prompt is empty (no spawn-prompt arg), STILL send a single Enter post-bootstrap to unblock any queued bootstrap dialogs.

7. **Token mint via orchestrator-ctl** (model on livetest-ceo-launch.sh Step 6):
   - Pre: `orchestrator-ctl --endpoint $LIVETEST_ADMIN_ENDPOINT agent-status <name> DEAD 2>/dev/null || true` (idempotent cleanup)
   - Mint: `orchestrator-ctl --endpoint $LIVETEST_ADMIN_ENDPOINT spawn <name> <role-upper>` (parse JSON token from output; preamble-skip via `text.index('{')`)
   - Write token into `.mcp.json` hermes entry's `ORCHESTRATOR_REG_TOKEN` env (preserve gemini entry; use Python json round-trip per existing precedent).
   - Token TTL: 60s — launch MUST complete + Claude MUST connect within window.

8. **Stdout contract (machine-readable; coordinator parses):**
   - On success: emit single line JSON: `{"name": "<name>", "agent_id": "<name>", "window": "livetest:<name>", "tmux_target": "livetest:<name>", "pid": <pid>, "parent_id": "<parent or null>"}`
   - On failure: emit single line JSON: `{"error": "<message>", "code": <rc>}` + exit RC≠0.

9. **Safety guards (refuse to run if):**
   - `LIVETEST_DIR` unset OR doesn't point to argus-v2-livetest path.
   - `LIVETEST_ADMIN_ENDPOINT` doesn't contain `argus-v2-livetest`.
   - Livetest daemon PID file missing or PID dead.
   - `LIVETEST_ALETHEIA_KEY` unset or file missing (parent context for mint; though we mint a NEW key for child).
   - Window-name collision detected.

## §2 — Counter-test (script-level; document in stderr how to invoke)

After authoring, write a brief test exercise (NOT pytest; doc in `<workdir>/TEST-EXERCISES.md`):

1. **Happy path:** spawn `--role test-pm --name pm-test-1 --parent-id test-ceo` → JSON-stdout returns window=`livetest:pm-test-1`; tmux capture-pane shows Claude prompt; teardown via `tmux kill-window -t livetest:pm-test-1`.
2. **Counter-test (collision):** invoke same `--name pm-test-1` again → RC=2; JSON-stderr has error; first window untouched.
3. **Counter-test (bad role):** `--role bogus-role --name pm-test-bogus` → RC=2 + clear stderr.
4. **Counter-test (missing parent-id for test-pm):** if test-pm without `--parent-id` → either default to test-ceo OR reject; document chosen behavior.

You do NOT need to RUN these tests — document them as operator validation procedures. (Strategy 1 dual-prong: no fixture-runs in worker scope.)

## §3 — Aletheia key mint pattern

The livetest Aletheia DB lives at `$ALETHEIA_DB_PATH` (set by env.sh → `/home/claude/Projects/argus-v2-livetest/data/aletheia/livetest.db`).

To mint a child scope-key in your script, you have two paths:
- **Option A (preferred; matches livetest-ceo-launch.sh pattern):** use `mcp__aletheia__create_key` via Python helper invoking the Aletheia MCP IF callable from script context. If not callable from shell, fall back to Option B.
- **Option B:** call `aletheia create-key --scope <scope> --agent-id <name> --output-path ~/.aletheia-livetest/keys/<name>.key` if such CLI exists; or write the key bytes directly via Python `sqlite3` insert against `$ALETHEIA_DB_PATH` (model on `bin/livetest-aletheia-init.sh` if it does this).

**INVESTIGATE** the Aletheia mint pattern at script-bootstrap time:
- Read `/home/claude/Projects/argus-v2-livetest/bin/livetest-aletheia-init.sh` to see how root key was minted.
- If `aletheia` CLI exists with `create-key` subcommand, use that.
- If only library-level access, embed Python heredoc invoking `aletheia.create_key()`.

Pick the cleanest fit; document choice in script header comment.

**A5 SEALED reminder:** NEVER echo the minted key bytes. Write keyfile mode 0400 atomically (temp file → rename).

## §4 — Disciplines (carry verbatim from Tier B + V2)

- **LC-T1:** absolute paths everywhere in script (no relative paths in `cd`).
- **LC-T4:** verify referenced binaries/commands exist (`command -v tmux`, `command -v orchestrator-ctl`, `command -v jq` or `python3`); fail-fast pre-flight (step 1a).
- **LC-T16:** full-consumption — your script's stdout contract is consumed by the coordinator (§2.1.2 worker, Wave 2); JSON shape MUST match §1.8 exactly so coordinator can parse without ambiguity.
- **LC-T18:** Hermes-Argus boundary — spawn uses orchestrator-ctl (Hermes-domain admin) for token mint; Argus surface NOT touched during spawn.
- **LC-T19:** variable rebinding hazard — avoid name collisions when sourcing env.sh + defining script-local vars. Prefix script-locals with `_` (e.g., `_LAUNCH_CMD`, `_TOKEN_JSON`) per banked `feedback_argus_module_logger_naming_convention` style.
- **A5 SEALED token-no-log:** NEVER capture token bytes/hash in script logs; truncated `${TOKEN:0:8}...` preview is fine per livetest-ceo-launch.sh precedent.
- **Strategy 1 dual-prong:** no pytest; document operator test procedures only.
- **LC-PR-A counter-test revert-prove:** the §2 counter-tests REVERT-PROVE the happy path (failure modes reject; happy path succeeds).

## §5 — Pre-flight (step 1a, before any tool use)

```bash
# Verify livetest env + tmux + orchestrator-ctl + python3 + Aletheia init script
test -d /home/claude/Projects/argus-v2-livetest && \
test -f /home/claude/Projects/argus-v2-livetest/env.sh && \
test -f /home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh && \
test -f /home/claude/Projects/argus-v2-livetest/bin/livetest-aletheia-init.sh && \
command -v tmux >/dev/null && \
command -v orchestrator-ctl >/dev/null && \
command -v python3 >/dev/null && \
echo "PRE-FLIGHT OK"
```

If pre-flight fails: STATUS_REPORT to pm-argus with the error + exit clean.

## §6 — §13 surface

When script complete + counter-test doc written, surface STATUS_REPORT to pm-argus:
- **Primary:** `mcp__hermes__send_message(target="pm-argus", message_type="STATUS_REPORT", payload="...")` with 1-line summary + file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.1 spawn-primitive LANDED; Read /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh + /home/claude/Projects/kyle-projects/argus/tier-c-harness-spawn-primitive-w1/TEST-EXERCISES.md`

After STATUS_REPORT trace_id confirmed, `exit` clean (banked worker post-§13 lingering doctrine — PM may send explicit `exit` if you linger).

## §7 — Out of scope

- Do NOT author `livetest-multi-coordinator.py` (§2.1.2; Wave 2 worker scope).
- Do NOT author chaos toolkit, smoke-verify, cross-PM probe, or docs (other waves).
- Do NOT modify `livetest-ceo-launch.sh` (already-working; reference only).
- Do NOT modify daemon code (§2.1.3 discovery worker's scope; you don't even need to read daemon source).
- Do NOT execute the script against live daemon (Strategy 1; no fixture-runs).
- Do NOT spawn child agents.

## §8 — Commit discipline

Use `git commit -o <paths>` (path-restricted; banked `feedback_pm_commit_always_use_dash_o_flag`) targeting EXACTLY:
- `bin/livetest-multi-spawn.sh`
- Any TEST-EXERCISES.md committed under livetest comms (optional — workdir-only is acceptable for skeleton).

Commit message convention: `feat(tier-c/harness/w1): livetest-multi-spawn.sh — multi-session spawn primitive (§2.1.1 PR-A)`

Repo: `/home/claude/Projects/argus-v2-livetest/`. Use absolute paths; `cd` to repo root before staging (banked `feedback_worktree_git_absolute_paths`).
