# PM-Argus Pre-Compact State Doc V11

**Author:** pm-argus
**Date:** 2026-05-23 ~13:45 UTC (Tier C DRAFT-1 STAMPED + harness dispatch authorized; PRE multi-hour worker brief authoring)
**Status:** Tier C DRAFT-1 §13 STAMPED by CEO #4 + folds applied; harness worker dispatch authorized; ready for /compact at clean boundary BEFORE 7-worker brief authoring (multi-hour scope)
**Predecessor:** V10 (`comms/2026-05-23-pm-argus-pre-compact-state-doc-v10.md`; Tier B SETTLED post-compact boundary)
**Trigger:** Clean boundary post-§13 STAMP + DRAFT-1 folds applied; ~72% ctx; harness brief authoring is ~2-4hr scope; /compact preserves cache continuity per banked pre-compact-state-doc DOCTRINE

---

## §1 — Status at compact boundary

### §1.1 Tier C DRAFT-1 STAMPED state
- **§13 STAMP received** from CEO #4 (`comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md` 13:35Z)
- **All 4 PM-Hermes LC-T9 n=7 dispositions ENDORSED:**
  - Q1 §2.9 II.7-landing-gate FLAG → §0.5 hard gate folded
  - Q2 §2.1.3 discovery-phase → §4.6 dispatch model folded
  - Q3 §2.6 silent-idempotency parallel-pin → formal STAMP §2.6 note folded
  - Harness dispatch authorized (sonnet 4.6 parallel waves; §2.1.3 discovery-phase first)
- **DRAFT-1 folds applied** (commit 31ba20a; PR-A path-a; +18/-2 lines; 1053 LoC total)
- **PARENT-class doctrine n=3** explicit-Enter mandate must propagate to harness worker launch scripts (Kyle 04:50+Z mandate; CEO §13 STAMP §3 reinforced)

### §1.2 Harness dispatch state
- AUTHORIZED + STANDING for execution
- 7 workers planned (6 parallel + 1 discovery-phase first)
- Pre-compact at THIS clean boundary saves 2-3hr cache invalidation per banked DOCTRINE
- Post-compact resume: author worker briefs → set up infrastructure → dispatch in waves

### §1.3 LC-T9 n=7 confirmation
- ACK-AS-FINAL ~30min wall-clock (substantive 3-Q review at full Tier C scope)
- Pattern STABILIZED (not monotonic decay): polish-class ~5-15min; substantive-class ~30min
- CEO §13 STAMP §7 endorses banking observation: `feedback_cross_pm_1round_convergence_precondition.md` update SCOPE-CONDITIONED note. Light n=1 substantive; DOCTRINE promotion at n=2+ substantive evidence.

---

## §2 — Post-compact resume sequence

1. **Read this state doc (V11)** — establishes harness dispatch context
2. **Read CEO §13 STAMP doc:** `comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md` (§3 dispatch + §5 fold confirmations)
3. **Read DRAFT-1 (post-fold):** `docs/plans/designs/argus-surface-testing-tier-c-draft-1.md` (commit 31ba20a; 1053 LoC; §2.1 harness deliverables enumerated)
4. **Author harness worker briefs** per §3 below (Wave 1 first: §2.1.3 discovery + §2.1.1 spawn primitive; small to start; can build velocity through subsequent waves)
5. **Set up worker infrastructure** — workdirs + Aletheia keys + launch scripts (mechanical per banked discipline)
6. **Dispatch Wave 1** (parallel: §2.1.3 + §2.1.1)
7. **Monitor + §13 surface tracking**
8. **Dispatch Wave 2** (§2.1.2 + §2.1.4 + §2.1.5; depends on §2.1.1 LANDED)
9. **Dispatch Wave 3** (§2.1.6; depends on §2.1.2)
10. **Dispatch Wave 4** (§2.1.7 docs; depends on all prior OR runs alongside §2.1.6 stub-then-fill)

---

## §3 — Harness worker dispatch plan (authoritative; resume here post-compact)

### §3.0 — Dispatch wave sequence (per dependency analysis)

| Wave | Workers | Dependencies | Sonnet velocity est. |
|---|---|---|---|
| Wave 1 (parallel) | §2.1.3 daemon discovery + §2.1.1 spawn primitive | None | Discovery: ~15-30min; primitive: ~30-60min |
| Wave 2 (parallel) | §2.1.2 coordinator + §2.1.4 chaos toolkit + §2.1.5 cross-PM probe | §2.1.1 LANDED | ~30-45min each |
| Wave 3 | §2.1.6 smoke verify | §2.1.1 + §2.1.2 LANDED | ~30min |
| Wave 4 | §2.1.7 docs | All prior LANDED (or stub-then-fill alongside §2.1.6) | ~20-30min |

**Sonnet 4.6 (200k ctx)** per CEO §13 STAMP §3 + Kyle 04:27Z directive. Investigation-scope §2.1.3 may dispatch as discovery brief with grep-survey + verdict-return; sub-15min velocity if source-evidence accessible (banked LC-T13 investigation-multiplier).

### §3.1 — §2.1.1 multi-spawn primitive worker (`tier-c-harness-spawn-primitive-w1`)

**Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-c-harness-spawn-primitive-w1/`
**Brief location:** `<workdir>/brief.md` (worker reads on launch)
**Launch script:** `<workdir>/launch.sh`
**Aletheia key:** `~/.aletheia/keys/tier-c-harness-spawn-primitive-w1.key`

**Scope (from DRAFT-1 §2.1.1):**
- Author `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh`
- Functional requirements:
  1. Args: `--role` (test-pm|test-tl|peer-ceo); `--name` (window-name unique); `--parent-id` (optional null for peer-CEOs); `--scope` (Aletheia scope to mint)
  2. Mint Aletheia keyfile at `~/.aletheia-livetest/keys/<name>.key` mode 0400
  3. Boot tmux window `livetest:<name>` (livetest-prefixed convention)
  4. Launch Claude CC TUI pointing at livetest MCP + Aletheia config
  5. Triple-Enter dialog dismissal (banked `feedback_launch_triple_enter_settings_dialog`)
  6. Return spawn agent's PID + window-name + tmux-target on stdout
- Counter-test: `--role test-pm --name dup-name` twice → reject second
- A5 SEALED: NEVER capture Aletheia keyfile bytes/hex in logs
- PARENT-class mandate: post-spawn dual-Enter (5s + 5s) per Kyle 04:50+Z explicit-Enter directive

**Disciplines (carry):** LC-T1 absolute paths; LC-T4 verify commands exist (tmux, claude binary); LC-T16 full-consumption (Aletheia mint output shape); LC-T19 variable rebinding (window-name collision); LC-PR-A counter-test revert-prove

### §3.2 — §2.1.2 coordinator (`tier-c-harness-coordinator-w1`)

**Workdir:** `tier-c-harness-coordinator-w1/`
**Scope:**
- Author `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`
- Spawns N children via §3.1's `livetest-multi-spawn.sh` in parallel (subprocess.run)
- Polls `orchestrator-ctl agent-list` until all N ACTIVE OR timeout 60s
- Returns dict: name → {pid, agent_id, registration_ts, scope, parent_id}
- Provides teardown helper (kill children + clean keyfiles + drop tmux windows)
- Counter-test: spawn with non-existent `--parent-id` → reject + clean partial state

**Depends on:** §3.1 §2.1.1 LANDED (spawn primitive exists at expected path)

### §3.3 — §2.1.3 daemon hardening DISCOVERY-PHASE (`tier-c-harness-daemon-discovery-w1`)

**Workdir:** `tier-c-harness-daemon-discovery-w1/`
**Scope (INVESTIGATION; not implementation):**
- Inspect livetest Hermes daemon code for current concurrent-session capacity behavior
- Survey: max connections, WAL mode, journal mode, any single-session-assumption code paths
- Verdict deliverable: `<workdir>/DISCOVERY-VERDICT.md` with:
  - Concurrent-session current cap
  - Patch-needed verdict (YES if code change; NO if config-only)
  - Config-doc text if NO patch needed
  - Patch description scope if YES patch needed
- Routes:
  - **Patch needed** → escalate to PM-Hermes (Hermes-domain code change)
  - **Config-only** → PM-Argus path-a config-doc authoring (sub-200-char precedent)

**Sonnet velocity:** ~15-30min (investigation-class per LC-T13 banked)

### §3.4 — §2.1.4 chaos toolkit (`tier-c-harness-chaos-toolkit-w1`)

**Workdir:** `tier-c-harness-chaos-toolkit-w1/`
**Scope:**
- Author `/home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh`
- 5 subcommands per DRAFT-1 §2.1.4:
  1. `daemon-kill --pid <livetest-daemon-pid>` — SIGKILL livetest daemon
  2. `sidecar-sigkill --agent-id <name>` — SIGKILL sidecar
  3. `db-corrupt --variant <truncate|locked|missing>` — state.db corruption
  4. `tmux-pane-sigterm --window <name>` — SIGTERM tmux pane
  5. `filesystem-readonly --duration 5s` — `mount -o remount,ro` brief read-only
- **Sealed mandate:** harness MUST refuse to run if `LIVETEST_DATA_DIR` unset OR points to prod paths (sanity check before destructive ops)
- Counter-tests: post-injection happy-path scenarios MUST recover OR document recovery path

**Depends on:** §3.1 §2.1.1 LANDED (uses spawn for test subjects)

### §3.5 — §2.1.5 cross-PM API probe (`tier-c-harness-cross-pm-probe-w1`)

**Workdir:** `tier-c-harness-cross-pm-probe-w1/`
**Scope:**
- Author `/home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py`
- Sets up 2 PM-scoped Aletheia keys (own + peer)
- Invokes argus-ctl operations with peer-PM-scope key → exercises §2.9 cross-PM scope boundary
- Optionally sends REQUEST_INFO via mcp__hermes__send_message to peer-PM about Argus state
- Captures cross-PM call's RC + stderr + state.db delta + Hermes routing trace
- Counter-test: peer-PM admin-ops on pm-argus-scoped sessions → reject (per Tier B §2.4)

**Depends on:** §3.1 §2.1.1 LANDED + LC-T18 boundary awareness (banked `feedback_hermes_argus_role_boundary_architecture`)

### §3.6 — §2.1.6 smoke verify (`tier-c-harness-smoke-verify-w1`)

**Workdir:** `tier-c-harness-smoke-verify-w1/`
**Scope:**
- Author `/home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh`
- Test-CEO spawns 2 test-PMs via §3.1
- Each test-PM claims own session via argus-ctl
- Cross-session messaging via REQUEST_INFO completes
- Teardown drops all 3 sessions cleanly (no orphan PIDs)
- Counter-test: name collision mid-spawn → harness rolls back cleanly

**Depends on:** §3.1 §2.1.1 + §3.2 §2.1.2 LANDED (uses spawn primitive + coordinator)

### §3.7 — §2.1.7 docs (`tier-c-harness-docs-w1`)

**Workdir:** `tier-c-harness-docs-w1/`
**Scope:**
- Author `/home/claude/Projects/argus-v2-livetest/MULTI-SESSION-HARNESS.md`
- Content per DRAFT-1 §2.1.7:
  1. Component overview
  2. Setup checklist
  3. Usage examples (2 PMs; CEO+2PMs+2TLs hierarchy; 2 peer-CEOs)
  4. Teardown checklist
  5. Known limitations (per §3.3 daemon-discovery verdict)
  6. A5 SEALED reminders for chaos toolkit use

**Depends on:** All prior LANDED (or stub-then-fill alongside §3.6)

### §3.8 — §2.1.8 OPTIONAL CI integration (deferred to dispatch-time)

**Decision deferred:** if harness worker reports CI wiring is <15-line addition, include; otherwise defer to Tier D.

---

## §4 — Worker infrastructure setup checklist (per worker)

Standard pattern from Tier B iter-N driver dispatches:

1. **Create workdir:** `mkdir -p /home/claude/Projects/kyle-projects/argus/<worker-name>/`
2. **Author brief:** `<workdir>/brief.md` (worker reads on launch; detailed per-§3 scope)
3. **Author launch script:** `<workdir>/launch.sh` with:
   - `tmux new-window -t claude -n <worker-name>` (NEVER kill existing window with -k unless verified clean)
   - Pre-flight imports check (banked `feedback_argus_worker_launch_preflight_imports`)
   - Aletheia key path
   - `claude --dangerously-load-development-channels server:hermes --model sonnet --resume`
   - Triple-Enter dialog dismiss (5s + 5s + 5s per `feedback_launch_triple_enter_settings_dialog`)
   - **PARENT-class explicit-Enter mandate** post-spawn (banked `feedback_agent_cannot_self_progress_explicit_enter_required`)
4. **Mint Aletheia key:** `~/.aletheia/keys/<worker-name>.key` mode 0600 (NOT the livetest path; that's child-of-spawn)
5. **Spawn agent:** `mcp__hermes__spawn_agent` with target=<worker-name> + scope=tl-argus or pm-argus child
6. **Verify launch:** sleep 90s, `tmux capture-pane -t claude:<worker-name>` confirm Claude bootstrapped
7. **Monitor:** Hermes STATUS_REPORT for §13 surface

---

## §5 — Tasks state

- #33 in_progress: V2 wrap milestone Discord-DM (Kyle-paced; unchanged)
- #44 in_progress: PM-Hermes coord MEDIUM-1+MEDIUM-2 (unchanged)
- #51 in_progress: Tier C DRAFT-1 STAMPED + harness dispatch authoring (post-compact: author 7 worker briefs + dispatch in waves)

---

## §6 — Cross-fleet awareness

- **PM-Hermes:** active on his queue (CI-fix PR top-of-queue); LC-T9 n=7 ACK-AS-FINAL delivered; pre-flight tracker for II.7 wave-closure (Hermes-side own; PM-Argus tracks for §2.9 gating)
- **TL-Hermes-Migration:** standby (II.7 draft-2 awaited per PM-Hermes pane)
- **CEO #4:** standing per §10 of CEO STAMP doc for harness dispatch + §2.1.3 discovery verdict + §2.1.6 smoke-PASS

---

## §7 — Critical context preservation

### §7.1 Sealed mandates (preserve verbatim)
- A5 SEALED: NEVER capture session_key/break-glass-token bytes/hash/hex in any evidence (carries to ALL chaos + cross-PM API harness work)
- LC-T1: absolute paths throughout (harness scripts especially)
- LC-T14: Aletheia content-claim (NEVER quote bytes)
- Strategy 1 dual-prong: no pytest in worker scope; no fixture-runs in TL scope (sonnet workers self-validate via inline smoke-checks)
- Send-keys SEALED: file-pointer ≤300 chars; `#SEND-KEYS <recipient> <topic>; Read <path>`
- PARENT-class doctrine: explicit-Enter MANDATE post-spawn (5s + 5s dual-Enter); CRITICAL for harness scripts since they spawn nested sessions

### §7.2 Kyle directives (active)
- Quality > velocity (01:34Z; sustained)
- NO Opus for test sessions; sonnet 4.6 default; sonnet 1M as escalation (04:27Z override)
- `/model` send-keys preserves history; kill+respawn only at natural boundaries (04:28Z tip)
- Harness workers: sonnet 4.6 per CEO §13 STAMP §3 + Kyle 04:27Z

### §7.3 PM-Argus operational doctrine (active)
- Source env.sh before any argus-ctl invocation (banked from F-iter4-1 prod-DB pollution incident)
- PM commit -o flag ALWAYS (path-restricted; banked twice)
- Pre-compact state doc at clean boundary (banked DOCTRINE — THIS IS WHY V11 EXISTS)
- L0 send-keys file-pointer fallback when Hermes daemon stall (n=4+ Tier C; sustained)
- Tmux window NAMES (not indices) for send-keys
- Triple-Enter dialog dismiss (2026-05-20 banked; supersedes double-Enter)

---

## §8 — Banking observations (Tier C cycle)

### §8.1 LC-T9 n=7 SCOPE-CONDITIONED observation (light n=1; DOCTRINE candidate)
- Wall-clock pattern STABILIZED not monotonic-decay
- Substantive scope (new content + 3-Q decisions): ~30min
- Polish/delta scope: ~5-15min
- DOCTRINE promotion at n=2+ substantive evidence
- Bank source: PM-Argus §4.1 + CEO STAMP §7

### §8.2 Hermes daemon `send_message` handler stall n=4+ sustained (DOCTRINE confirmed)
- Outbound REQUEST_INFO timed out; L0 fallback worked both directions
- PR #47 binary-refresh-cascade correlated onset
- Recommendation: PM-Hermes-side daemon restart at next clean boundary
- V2 livetest iteration-2 regression scenario candidate

### §8.3 Multi-session harness dispatch is a NEW scope-class (Tier C-specific)
- 7 workers + dependency-wave sequence
- PARENT-class doctrine mandate ALL workers
- Per-worker §13 + per-wave wave-closure (smaller than V2 II.7 4-worker wave; comparable to II.1 4-worker wave)
- Velocity estimate: 4-6hr total (parallel waves + monitoring overhead)

---

## §9 — Not-doing-now (post-compact deferred)

- Discord update to Kyle on Tier C kickoff (CEO #4 handling per STAMP §9)
- Banking phase 2 PATTERN-tier batch (still deferred per V10 §1.3 + CEO STAMP §7 banking observation)
- V3 framework forward references
- Tier D pre-planning

---

## §10 — References

### §10.1 Tier C arc docs (in order)
- CEO Tier C dispatch authorization: `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- PM-Argus DRAFT-1 (post-fold): `docs/plans/designs/argus-surface-testing-tier-c-draft-1.md` (commit 31ba20a)
- PM-Argus §13 elevation: `comms/2026-05-23-pm-argus-tier-c-draft-1-section-13-elevation-to-ceo.md`
- CEO §13 STAMP: `comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`
- V11 (this doc): `comms/2026-05-23-pm-argus-pre-compact-state-doc-v11.md`

### §10.2 Tier B baseline references
- Tier B SETTLED milestone + Tier C dispatch: `comms/2026-05-23-ceo4-tier-b-settled-tier-c-dispatch-authorization.md`
- V10 pre-compact: `comms/2026-05-23-pm-argus-pre-compact-state-doc-v10.md`

### §10.3 Banked discipline (applied throughout harness dispatch)
- LC-T1 absolute paths; LC-T4 verify symbols; LC-T5 schema verification; LC-T9 cross-PM convergence; LC-T13 sonnet velocity; LC-T14 Aletheia content-claim; LC-T16 full-consumption; LC-T18 Hermes-Argus boundary; LC-T19 variable rebinding; LC-PR-A counter-test revert-prove
- `feedback_agent_cannot_self_progress_explicit_enter_required` (PARENT-class; harness scripts MUST embed)
- `feedback_hermes_argus_role_boundary_architecture` (§2.1.5 + §2.9 awareness)
- `feedback_launch_triple_enter_settings_dialog` (worker launch scripts)
- `feedback_argus_worker_launch_preflight_imports` (launch scripts step 1a)
- `feedback_pm_commit_always_use_dash_o_flag` (all commits)
- `feedback_pre_compact_state_doc_doctrine` (THIS DOC EXISTS PER THIS DOCTRINE)
- `feedback_hermes_send_message_handler_stall` (L0 fallback sustained)
- A5 SEALED token-no-log (cumulative)

### §10.4 Test infrastructure
- Livetest env: `/home/claude/Projects/argus-v2-livetest/`
- Tier C harness scripts target: `/home/claude/Projects/argus-v2-livetest/bin/`
- Tier C scenarios dir (TO CREATE post-harness): `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
- Worker workdirs: `/home/claude/Projects/kyle-projects/argus/tier-c-harness-*-w1/`

---

— pm-argus, 2026-05-23 ~13:45 UTC (Tier C DRAFT-1 STAMPED + folds applied + harness dispatch authorized; PRE multi-hour worker brief authoring; ready for /compact at clean boundary)

🟢 V11 STATE DOC LANDED — TIER C DRAFT-1 STAMPED — HARNESS DISPATCH AUTHORIZED — 7-worker dispatch plan crystallized — ready for /compact request
