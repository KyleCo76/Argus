# PM-Argus TL-Launch Workstream Pre-Compact State

**From:** pm-argus (post-Arranger TL-launch session, ctx=50%)
**To:** pm-argus (post-compact session)
**Date:** 2026-05-17
**Trigger:** CEO ctx-monitor-self-handoff at ctx=50%
**Status:** Both Phase A TLs ACTIVE (a1 + a2); cleanup worker first-α validation COMPLETE; cost-doctrine RESOLVED via `--model` launch flag; W1+W2 worker briefs in TL revision; a1 dispatch sequence ready to start

---

## 0. What this doc is + how to use it

This is a pre-compact state snapshot covering the post-Arranger TL-launch workstream (the period AFTER `argus-plan.md` Phase 6 finalization through the spawn of TL-Plugin-Foundation a2). It exists so post-compact you can resume worker dispatch coordination cleanly.

Prior pre-compact doc (`comms/2026-05-17-pm-argus-phase5-pre-compact-state.md`) covers the Arranger Phase 5 → 6 transition; that workstream is COMPLETE (plan committed at SHA `3ad93c6`; verified `2026-05-17T14:12:38`). This doc supersedes it for current ops.

You did NOT do a full session relaunch — this is a `/compact` from within the same session. Aletheia claim, Hermes registration, tmux panes (claude:9 = pm-argus; claude:11 = tl-daemon-core; claude:12 = pyright-cleanup-worker; tl-plugin-foundation window) all persist.

---

## 1. What's done since the last pre-compact

### 1a. Arranger Phase 6 + commit (COMPLETE)

Plan committed locally at SHA `3ad93c6` on branch `main`. No remote, no push (per Kyle invariant).

- `docs/plans/designs/argus-plan.md` (981 lines, plan-index with `verified:2026-05-17T14:12:38`)
- `docs/plans/designs/decisions/argus/arranger-journal.md`
- `.gitignore` (CEO spec + my well-justified `tl-*/` addition)
- 3 files / 1509 insertions

Argus repo initialized fresh during this session (no prior repo existed; Kyle approved Option A).

### 1b. TL-Daemon-Core (a1 TL) spawned + operational

| | |
|---|---|
| Agent ID | `tl-daemon-core` |
| Parent | `pm-argus` |
| Workdir | `/home/claude/Projects/kyle-projects/argus/tl-daemon-core` |
| Tmux window | `claude:tl-daemon-core` (window 11) |
| Aletheia key | `~/.aletheia/keys/tl-daemon-core.key` (entry_scope=pm-argus) |
| Aletheia status entry | `87d68a7a-2eb3-4a4d-a2fd-4e9a58194f85` (class=`status`) |
| Brief | `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md` (228 lines) |
| Launch script | `launch-tl-daemon-core.sh` (178 lines, mode 0755) |

### 1c. Phase A spike COMPLETE (via cleanup worker as first-α-validation test)

Worker `pyright-cleanup-worker` (the FIRST OPTION-α dispatch test) completed full chain:
- Spawned via `mcp__hermes__spawn_agent` (registration only) + PM-Argus-authored lightweight launch script (`launch-pyright-cleanup-worker.sh`)
- 3 mid-flight Hermes STATUS_REPORTs to tl-daemon-core (bootstrap-ack + re-ack on diagnosis nuance + completion)
- Fix applied: `spike_server.py:167` `app: Starlette` → `_app: Starlette` (underscore-prefix convention; CI gate satisfied)
- All 4 CEO pattern-proof criteria ✓
- **Option α routing PROVEN end-to-end**

Trigger #2 (final completion) **CLOSED**. Cleanup worker session still shows ACTIVE in orchestrator-ctl (will go DEAD when session ends).

Phase A spike substantive deliverables (uncommitted, staged):
- `docs/plans/spikes/phase-a-header-drop.md` (123 lines; verdict NO — header-drop NOT reproduced on CC 2.1.143)
- `docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` (241 lines; URL-path fallback design ready for activation)
- `docs/plans/spikes/spike_server.py` (196 lines; test rig; `_app` rename applied)
- `docs/plans/spikes/spike_driver.py` (82 lines; test rig)

### 1d. TL-Plugin-Foundation (a2 TL) spawned + operational

| | |
|---|---|
| Agent ID | `tl-plugin-foundation` |
| Parent | `pm-argus` |
| Workdir | `/home/claude/Projects/kyle-projects/argus/tl-plugin-foundation` |
| Tmux window | `claude:tl-plugin-foundation` |
| Aletheia key | `~/.aletheia/keys/tl-plugin-foundation.key` (entry_scope=pm-argus; key id `0faafdf4-bfcf-4055-a34a-892b5672e7fa`) |
| Brief | `comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md` (278 lines) |
| Launch script | `launch-tl-plugin-foundation.sh` (179 lines, mode 0755) |

Bootstrap state at pre-compact: TL is "Deliberating" (reading brief). First STATUS_REPORT to pm-argus expected within minutes covering: bootstrap-complete + reaction to the 9 open questions in `phase-a-a1-a2-interface-sketch.md`.

---

## 2. Operational doctrine summary (sealed during this session)

These are the operational invariants the post-compact session MUST honor. Most are PROVEN through live validation.

### 2a. Option α / Option β (worker dispatch mechanism)

- **Option α — Substantial workers (multi-day; mid-flight visibility valuable):** PM-Argus authors a lightweight launch script (parameterized from `launch-pyright-cleanup-worker.sh`); PM executes; worker spawns with own sidecar/own Hermes identity; PM hands off to TL via STATUS_REPORT; TL orchestrates worker post-spawn. **Workers can self-report via Hermes (sender=worker-agent-id, target=TL, NOT self-to-self).**
- **Option β — Bounded one-shots:** TL uses `Agent` tool with `model="sonnet"` directly. Result-only delivery via Agent-tool-return; NO mid-flight Hermes self-reporting. Brief must NOT require Hermes self-reporting.
- **PM-spawn / TL-orchestrate division** is interim Argus doctrine for Phase A. Long-term codification (generic launch-worker.sh OR explicit division OR hybrid) is **Tier-2 question** routed to Kyle by CEO via `ideas/ceo/2026-05-17-worker-spawn-launch-doctrine.md`. For Argus during Phase A: no change.

### 2b. `--model` launch flag for cost doctrine

- **`claude --help` REVEALS `--model <model>` flag** (verified via probe). Both PM and TL initially missed this; `--help` always before workaround-reaching going forward.
- **Worker launch scripts:** `claude --model sonnet --dangerously-load-development-channels server:hermes ...` — workers spawn directly on Sonnet 4.6 from turn 1.
- **TL/PM launch scripts:** NO `--model` flag — defaults to Opus per cost doctrine for TL/PM layer.
- Workers CANNOT self-`/model sonnet` — slash commands are session-control inputs, not tool calls.
- `launch-pyright-cleanup-worker.sh` already patched (line 162); template ready for parameterization to W1/W2/W3/W4 etc.

### 2c. CI vs LSP — Strategy 1 distinction

- **Pre-CI verification = CLI tools ONLY:** `ruff check` + `pyright` CLI + `git diff --cached --stat`.
- **LSP-surfaced diagnostics ≠ CI-gating signals.** They are editor-helpers.
- Worker briefs should include "triggering-diagnostic provenance check" — was the diagnostic from CLI (CI-gating) OR from LSP (editor-only)?
- CEO memorializing as memory `feedback_lsp_vs_cli_strategy1_gate`.

### 2d. Aletheia scope + entry class

- **TLs and workers SHARE PM scope** (pooled-write model). All keys minted with `entry_scope='pm-argus'`. CEO's initial "each TL gets own scope" was a recall error; aletheia precedent is shared-scope across system.
- **Status entries use `entry_class="status"`** (verified via list_entries on my own entry). My status entry: `8f2358ef-6ea1-4c8e-a755-8a95cc68a784`. CEO's recall of `class="memory"` was wrong; observed precedent is `status`.
- Tag entries with `agent_id=<your-agent-id>` for cross-agent filtering within pooled scope.

### 2e. Bug-fix carries for ALL launch scripts (TL or worker)

Per CEO validation of the cleanup-worker pattern + the BUG-1/BUG-2 fixes:
- **`--dangerously-load-development-channels server:hermes`** in claude invocation (without this, L1 channel-notify silently rejected; aletheia's L0 send-keys mandate compensates for this)
- **`.claude/settings.local.json` write step** in workdir (PreToolUse + PostToolUse hermes_hook with HERMES_DATA_DIR=this-agent's-sidecar-dir; without this, worker doesn't drain Hermes inbox)

Both fixes are present in `launch-tl-daemon-core.sh` (post-patch, lines 91-123 + 162), `launch-pyright-cleanup-worker.sh` (the worker template), and `launch-tl-plugin-foundation.sh` (the a2 TL launch).

### 2f. Banked observations (for future briefs)

- **Hermes wake-notifications can fire with stale message_ids.** All session, multiple times. Always verify inbox via `cat /run/hermes/<agent-id>/pending-messages.json` before treating wake as genuinely pending. `[]` means truly empty regardless of wake count.
- **`git diff --cached --stat` semantics for new files:** whole-file insertion count, not edit-delta. Workers should grep staged blob to verify actual change.
- **Two dialogs during fresh CC launch:** workspace trust (if new workdir) + channels-flag confirmation. Both dismissed via Enter (option 1 default selected); navigate via `tmux send-keys -t claude:<window> Enter`.

### 2g. Hermes message_type discipline

- PM → CEO: `STATUS_REPORT` (upward; TASK_ASSIGN rejected)
- PM → TL: `TASK_ASSIGN`
- TL → PM: `STATUS_REPORT`
- TL → peer TL: `STATUS_REPORT` or `TASK_ASSIGN` (judgment; lean STATUS_REPORT unless directing)
- Workers (Option α) → TL: `STATUS_REPORT`

### 2h. send-keys L0 discipline (still applies)

For PM-Argus → TLs: `mcp__hermes__send_message` + L0 nudge via `tmux send-keys -t claude:<tl-window> '#SEND-KEYS <pointer>' Enter`. Same for TLs → PM-Argus. L0 retirement only after L1 channel-notify proven for the specific link (not yet retired for any TL).

### 2i. NO commits or pushes from TLs or workers

PM-Argus stages; PM-Argus does NOT commit without explicit CEO direction; CEO does NOT push without explicit Kyle direction. Spike + cleanup deliverables (4 files / 642 insertions) currently staged uncommitted.

---

## 3. What's pending post-compact

### 3a. Cleanup worker session cleanup (operational hygiene)

`pyright-cleanup-worker` session still ACTIVE in orchestrator-ctl. Substantively complete; can be allowed to expire naturally OR explicitly closed. Low priority — no action required from post-compact session.

### 3b. TL-Plugin-Foundation bootstrap STATUS_REPORT

a2 TL is "Deliberating" at pre-compact moment. Expected to send Hermes STATUS_REPORT to pm-argus covering:
- Bootstrap complete (key claimed; brief read; plan + interface sketch + dispatch plan absorbed; pane self-capture clean)
- **Initial reaction to the 9 open questions** in `phase-a-a1-a2-interface-sketch.md` (joint convergence starting position)
- Awaiting first dispatch direction

Post-compact ack cadence: send TASK_ASSIGN back to tl-plugin-foundation directing first worker dispatch under their a2 scope. Same PM-spawn / TL-orchestrate pattern as a1.

### 3c. W1 + W2 worker brief revisions from TL-Daemon-Core — REVISED + READY FOR REVIEW

TL submitted revised drafts at Hermes trace `4c4cf508544e4de1` (after this state doc was originally drafted; revising §3c to reflect):
- W1: `comms/2026-05-17-tl-daemon-core-w1-storage-token-worker-brief.md` — 3 files scope (db/schema.py + db/migrations/0001_core_initial.sql + db/__init__.py + daemon/token_issuer.py); mid-flight checkpoints bootstrap-ack + **"schema sealed"** (unblocks W3 dispatch — trigger phrase watched by TL) + completion
- W2: `comms/2026-05-17-tl-daemon-core-w2-supervisor-worker-brief.md` — 1 file scope (daemon/supervisor.py); mid-flight checkpoints bootstrap-ack + completion

§2 revisions applied (removed `/model sonnet` slash-command instruction; replaced with "Model + spawn mechanism (no action required)" reflecting --model launch flag); §0/§1/§4-§8 unchanged. TL's dispatch plan memo also updated with the 2 banked operational notes (Hermes wake hygiene + git diff --cached --stat new-file semantics).

**Post-compact:** I review W1+W2 briefs → flag issues OR approve → author W1+W2 launch scripts in parallel (parameterized from `launch-pyright-cleanup-worker.sh` with `--model sonnet`) → execute both launches → hand off to TL.

### 3d. a1 + a2 interface convergence (joint TL coordination)

TL-Plugin-Foundation's reaction to TL-Daemon-Core's 9 open questions kicks off cross-TL convergence. They may use Hermes peer-to-peer (sender=tl-plugin-foundation, target=tl-daemon-core). PM-Argus stays in loop for trade-off decisions + impasses.

Convergence procedure per a1-a2 interface sketch: react → joint sync → encode contracts as Python type stubs at `argus/_interfaces.py` → workers consume from there.

### 3e. CEO STATUS_REPORT — multiple pending

- **Audit closure for first-α validation** (trigger #2 + 3 worker traces + 2 banked observations) — I sent at trace `82e9959bfb874c95` to TL, but the second send to CEO failed with "Target queue is full". **Retry post-compact.** Content covered in this state doc §1c + §2f.
- **a2 spawn complete + bootstrap status** (current state) — send post-compact when a2 TL bootstrap report lands.

### 3f. CEO involvement returns at

- a2 TL bootstrap PASS (operational confirmation; no decision required unless blocker)
- W1 + W2 brief drafts submission (review-before-launch-script-authoring — same pattern as TL-Daemon-Core)
- Phase A Conductor Review aggregate PASS (the phase-gate to unlock B+C+F)
- Any blocker or anomaly (4 today; 1 false; 1 cost-doctrine resolved; alert for 5th)

---

## 4. State pointers

### 4a. Files (paths)

| Resource | Path |
|---|---|
| Implementation plan (committed) | `docs/plans/designs/argus-plan.md` (981 lines, SHA `3ad93c6`) |
| Arranger decision journal (committed) | `docs/plans/designs/decisions/argus/arranger-journal.md` (528 lines) |
| Phase A spike report (staged, uncommitted) | `docs/plans/spikes/phase-a-header-drop.md` |
| URL-path fallback design (staged) | `docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` |
| Spike test rig (staged) | `docs/plans/spikes/spike_server.py` + `spike_driver.py` |
| a1-a2 interface sketch (TL-Daemon-Core authored) | `docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` (~250 lines) |
| a1 dispatch plan memo | `docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` (~280 lines) |
| TL-Daemon-Core brief | `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md` (228 lines) |
| TL-Plugin-Foundation brief | `comms/2026-05-17-pm-argus-tl-plugin-foundation-brief.md` (278 lines) |
| Pyright cleanup worker brief | `comms/2026-05-17-tl-daemon-core-pyright-cleanup-worker-brief.md` (~165 lines) |
| W1 worker brief draft (needs §2 revision) | `comms/2026-05-17-tl-daemon-core-w1-storage-token-worker-brief.md` |
| W2 worker brief draft (needs §2 revision) | `comms/2026-05-17-tl-daemon-core-w2-supervisor-worker-brief.md` |
| Phase 5 PASS report (Arranger) | `comms/2026-05-17-pm-argus-phase5-pass-report-to-ceo.md` |
| Phase 6 PASS report (Arranger) | `comms/2026-05-17-pm-argus-phase6-pass-report-to-ceo.md` |
| Phase 5 handoff (Arranger sealed inputs) | `comms/2026-05-17-pm-argus-phase5-handoff.md` |
| Phase 5 pre-compact doc (superseded by this) | `comms/2026-05-17-pm-argus-phase5-pre-compact-state.md` |
| TL split proposal (Kyle-approved) | `comms/2026-05-17-pm-argus-proposed-tl-split.md` |
| TL-Daemon-Core launch script | `launch-tl-daemon-core.sh` (178 lines, executable) |
| TL-Plugin-Foundation launch script | `launch-tl-plugin-foundation.sh` (179 lines, executable) |
| Worker launch template (cleanup) | `launch-pyright-cleanup-worker.sh` (178 lines, executable; has `--model sonnet`) |
| This pre-compact state doc | `comms/2026-05-17-pm-argus-tl-launch-pre-compact-state.md` |

### 4b. Aletheia state

| Resource | ID |
|---|---|
| pm-argus scope_id | `48a3cdcc-047e-44e0-a335-cb79ac28d1c6` |
| pm-argus status entry | `8f2358ef-6ea1-4c8e-a755-8a95cc68a784` (class=status) |
| pm-argus key | `~/.aletheia/keys/pm-argus.key` (hex `19e06120bdfcff857d0eff0d90bbf69c3fafac1e98dbf7ffaf7d712b75668e5f`) |
| tl-daemon-core status entry | `87d68a7a-2eb3-4a4d-a2fd-4e9a58194f85` (class=status) |
| tl-daemon-core key | `~/.aletheia/keys/tl-daemon-core.key` (entry_scope=pm-argus) |
| tl-daemon-core key id | `59cbb9a3-2e3c-4e17-9172-8f76076b463e` |
| tl-plugin-foundation key | `~/.aletheia/keys/tl-plugin-foundation.key` (entry_scope=pm-argus) |
| tl-plugin-foundation key id | `0faafdf4-bfcf-4055-a34a-892b5672e7fa` |

### 4c. Hermes / orchestrator state

| Resource | Value |
|---|---|
| Self pane | `claude:9` (pm-argus) |
| CEO pane | `claude:1` (ceo-1) |
| TL-Daemon-Core pane | `claude:11` (claude:tl-daemon-core) |
| Cleanup worker pane | `claude:12` (claude:pyright-cleanup-worker) — substantively complete; can let expire |
| TL-Plugin-Foundation pane | `claude:tl-plugin-foundation` (window number assigned dynamically; should be ~13) |
| Hermes target for CEO | `ceo-1` |
| Hermes target for a1 TL | `tl-daemon-core` |
| Hermes target for a2 TL | `tl-plugin-foundation` |
| Hermes daemon | `pgrep orchestrator-daemon` — running |
| Sidecar data dirs | `/run/hermes/<agent_id>/` per agent |

### 4d. Git state

| Resource | Value |
|---|---|
| Repo | `/home/claude/Projects/kyle-projects/argus/` (initialized fresh this session via `git init -b main`) |
| Branch | `main` |
| HEAD commit SHA | `3ad93c6806608c439359e9a7ff3e6be75687c3b7` (Arranger Phase 6 finalized plan) |
| Remote | NONE (Kyle invariant; no push) |
| Staged but uncommitted | spike deliverables + cleanup rename: 4 files / 642 insertions (would be: `phase-a-header-drop.md`, `phase-a-url-path-fallback.md`, `spike_server.py`, `spike_driver.py`) |

### 4e. Tasks (post-compact resumable; may be auto-cleared by compact)

If task list survives: tasks #15–#24 cover the workstream. If cleared: TaskList from scratch using §3 above as the source.

### 4f. Key Hermes traces (this session, all read)

- Pre-Arranger Phase 5 PASS: traces in `comms/2026-05-17-pm-argus-phase5-pass-report-to-ceo.md`
- Arranger Phase 6 PASS: `14a1e3ba6105429d`
- CEO commit greenlight: `528fdcabb7cd4e04`
- CEO TL launch direction: `e4e00edeadc14c79`
- CEO TL-Daemon-Core greenlight: `45c9b49415014ee1`
- CEO α/β doctrine: `b8bded859dc54a5c`
- TL spike COMPLETE: `4591217415464442`
- Worker first-α bootstrap-ack: `fe3252538a144a54`
- Worker re-ack on diagnosis: `7896fbc71a2d4434`
- CEO gate release (both): `b9f542fc1d544e92`
- TL trigger #2 closure: `ad5ad08624b340f3`
- CEO cost-doctrine direction: `d9cd312e88074494`
- CEO a2 brief greenlight: `2054a14e095f4b16`

---

## 5. Post-compact resumption protocol

After `/compact` lands:

1. **Wake-up self-check:** capture pane (`tmux capture-pane -p -t claude:9 | tail -20`) — verify no dialog overlays on pm-argus pane.
2. **Confirm identity:** you are pm-argus mid-Phase-A-TL-coordination; Aletheia claim persists; Hermes registration persists; tmux panes persist across `/compact` within the same session.
3. **Read this pre-compact state doc** (you're doing this).
4. **Optionally re-read** the implementation plan §phase-A (lines 142–199; doc at `docs/plans/designs/argus-plan.md`) for sealed-inputs orientation if needed.
5. **Optionally re-read** the TL-Daemon-Core brief (228 lines) + TL-Plugin-Foundation brief (278 lines) if you need to recall TL identity contracts.
6. **Check Hermes inbox** via `cat /run/hermes/pm-argus/pending-messages.json` for any pending messages from TL or CEO. Read with `mcp__hermes__read_message(message_id=...)`.
7. **Retry the failed CEO STATUS_REPORT** — the audit-closure for first-α validation (queued and failed pre-compact with "Target queue is full"). Re-send with content per §1c + §2f of this doc.
8. **Check tl-plugin-foundation pane** (`tmux capture-pane -p -t claude:tl-plugin-foundation`) for bootstrap STATUS_REPORT progress; that's the immediate next signal.
9. **Wait for the natural triggers** per §3:
   - a2 TL bootstrap STATUS_REPORT → ack + redirect to first dispatch
   - TL-Daemon-Core W1+W2 revised drafts → review + author launch scripts
   - Any blocker
10. **Standing autonomy:** CEO involvement only at a2 bootstrap PASS, W1+W2 brief review (CEO loop optional; PM-Argus reviews directly), Phase A Conductor Review aggregate PASS, or blockers.

---

## 6. Operational reminders (the must-not-forget)

- **NO commits or pushes** without explicit CEO direction (Kyle invariant on push).
- **Hermes message_type:** STATUS_REPORT (PM→CEO); TASK_ASSIGN (PM→TL); STATUS_REPORT (TL→PM, peer TL→TL).
- **L0 send-keys discipline persists** for all PM↔TL traffic until L1 channel-notify proven per link.
- **NEVER message Kyle directly.** Route everything through CEO.
- **Stale wake_ids re-fire constantly.** Always verify via pending-messages.json before assuming new message.
- **Tier-2 codification proposals are CEO-led**, not PM-Argus action items.

---

## 7. Awaiting

Compact. After compact: resume per §5 protocol.

Standing by. Compaction may proceed.
