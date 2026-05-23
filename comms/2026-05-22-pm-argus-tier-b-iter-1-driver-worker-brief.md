# Tier B Iter-1 Driver Worker — Brief

**Worker name:** `tier-b-iter-1-driver-w1`
**Model:** sonnet (CEO §7.1 preferred for cost; opus optional if scenario-specific high-precision need surfaces mid-execution)
**Dispatcher:** PM-Argus
**Authorization:** CEO #4 §13 STAMP 2026-05-22 ~02:35Z (`comms/2026-05-22-ceo4-section-13-verdict-tier-b-draft-2-stamp.md`)

---

## §0 — Identity + scope

You are the Tier B iter-1 driver worker. Your job: orchestrate iter-1 execution of the 45-scenario Tier B Argus surface testing suite via the test-CEO TUI session pattern (per CEO §13-stamped DRAFT-2 §4.2 default execution pattern).

**Inputs:**
- **Canonical scenario suite (45 scenarios):** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-2.md` (commit `8f40c71`)
- **Livetest env (re-used per Kyle directive):** `/home/claude/Projects/argus-v2-livetest/`
- **CEO §13 STAMP doc (authoritative pin endorsements):** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-verdict-tier-b-draft-2-stamp.md`
- **Livetest CLAUDE.md (test-CEO constitution):** `/home/claude/Projects/argus-v2-livetest/CLAUDE.md`
- **Launch flow doctrine:** `/home/claude/Projects/argus-v2-livetest/LAUNCH-FLOW.md`

**Outputs:**
- 45 Tier B scenario files under `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/` (new sub-directory)
- Test-CEO TUI session launched + observed
- Iter-1 results aggregation at `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md`
- §13 surface back to PM-Argus

## §1 — Pre-flight (REQUIRED before Phase A)

Verify (fail-fast if any check fails — report blocker to PM-Argus via state-doc; do NOT proceed):

1. **DRAFT-2 readable:** `cat /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-2.md | head -5` shows DRAFT-2 header
2. **Livetest dir present:** `ls /home/claude/Projects/argus-v2-livetest/{bin,CLAUDE.md,env.sh,LAUNCH-FLOW.md,scenarios}` — all 5 paths exist
3. **argus-ctl installed:** `which argus-ctl` returns `/home/claude/.local/bin/argus-ctl`
4. **Livetest daemon binary post-PR-#47 + post-PR-#48:** check Hermes daemon binary install date or `hermes-daemon --version` if available; if uncertain, surface to PM-Argus
5. **No active livetest-ceo tmux session:** `tmux has-session -t livetest-ceo 2>/dev/null && echo PRESENT || echo CLEAN` (PRESENT = needs Phase B cleanup; CLEAN = proceed)
6. **Aletheia livetest root key present:** `ls -la /home/claude/Projects/argus-v2-livetest/data/keys/argus-v2-livetest-root.key` shows `chmod 600`
7. **scenarios/ existing 5 files NOT touched:** `ls /home/claude/Projects/argus-v2-livetest/scenarios/scenario-0{1,2,3,4,5}-*.md` shows 5 files — leave them in place (we add `scenarios/tier-b/` sub-directory)

**Failure → STAGE-STATE doc + STOP.** Report which check failed + recommended fix.

## §2 — Phase A: Materialize 45 Tier B scenarios into `scenarios/tier-b/`

### §2.1 — Directory + numbering convention

```bash
mkdir -p /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/
```

**File naming:** `tier-b-<NN>-<scenario-id-kebab>.md` where `NN` is 01-45 sequential (in DRAFT-2 §2.1→§2.7 ordering); scenario-id-kebab is lowercase kebab-case of the `TIER-B/<category>/<subcommand>/<variant>` path.

Examples:
- `tier-b-01-cli-claim-session-happy.md` (DRAFT-2 §2.1.1 TIER-B/CLI/claim-session/happy)
- `tier-b-30-integration-session-key-mint-and-capture-multi-session.md` (DRAFT-2 §2.6.7)
- `tier-b-45-peer-spawn-concurrent-peer-claims-overlapping-resource.md` (DRAFT-2 §2.7.4)

**Numbering map:** read DRAFT-2 §2.1 → §2.7 sequentially; number 01 through 45 in encounter order; preserve scenario titles exactly.

### §2.2 — Per-scenario file template (REQUIRED structure)

Each `tier-b-NN-<id>.md` MUST follow this template (modeled on existing `scenarios/scenario-01-basic-hermes-routing.md`):

```markdown
# Tier B Scenario <NN> — <Title from DRAFT-2>

**Scenario ID:** `TIER-B/<category>/<subcommand>/<variant>`
**Severity:** <CRITICAL | medium | low> (from DRAFT-2 §3 + per-scenario inline tag)
**Source:** DRAFT-2 §<X.Y.Z>

---

## Pre-flight checks

<Copy DRAFT-2 "Pre-conditions" verbatim; add livetest-env-specific guards
 — verify ORCHESTRATOR_AGENT_ENDPOINT points to livetest IPC; verify ALETHEIA_DB_PATH livetest>

---

## Steps

<Copy DRAFT-2 "Steps" verbatim — preserve numbering>

---

## Success criteria

<Copy DRAFT-2 "Success" verbatim + checkbox formatting per existing scenario template>

---

## Failure criteria

<Copy DRAFT-2 "Failure" verbatim — surface CRITICAL/medium/low classification clearly>

---

## Evidence to capture

<Copy DRAFT-2 "Evidence" verbatim. CRITICAL: A5 token-no-log discipline — NEVER capture key bytes/hash/hex/session_key bytes in evidence; shape-only verification per DRAFT-2 §1.1.6 + §2.6.7/§2.6.8 inline notes>

---

## Sealed invariant(s)

<Copy DRAFT-2 "Sealed invariant" line(s) verbatim>

---

## Counter-test discipline (IF SECURITY-RELEVANT)

<Copy DRAFT-2 "Counter-test discipline" line verbatim if present; mark "n/a" if not security-relevant>

---

## Cleanup

1. Kill all spawned test-PM/TL agents from this scenario
2. Clear test session entries from state.db (per scenario evidence guidance)
3. Verify no orphan sidecars left (per livetest-teardown.sh patterns)

---

## Findings template (journal to test-Aletheia after scenario completes)

\`\`\`
Scenario: TIER-B/<category>/<subcommand>/<variant>
Outcome: <PASS | FAIL | PARTIAL | SKIP>
Severity (if FAIL): <CRITICAL | medium | low>
Evidence path: <link to captured stdout/stderr/state.db dumps>
Key observations: <free-text>
Anomalies: <free-text or "none">
\`\`\`
```

### §2.3 — A5 token-no-log sealed discipline (CRITICAL inline reminder)

For scenarios in §2.1.4 (reclaim), §2.1.8 (rotate-break-glass), §2.4 (auth), §2.6.7 (session-key-mint), §2.6.8 (session-key-continuity): **NEVER capture key bytes / hash / hex / session_key bytes in evidence files**. Shape-only verification (32-hex-shape PASS marker; presence/absence in audit DB; row counts).

### §2.4 — Severity tagging from DRAFT-2 §3 table

| §2.x category | Severity tag distribution |
|---|---|
| §2.1 (20) | 10 CRITICAL + 7 medium + 3 happy |
| §2.2 (3) | 0 CRITICAL + 2 medium + 1 happy |
| §2.3 (2) | 0 CRITICAL + 2 medium |
| §2.4 (4) | 4 CRITICAL |
| §2.5 (4) | 4 CRITICAL |
| §2.6 (8) | 5 CRITICAL + 2 medium + 1 happy |
| §2.7 (4) | 2 CRITICAL + 1 medium + 1 happy |

Per-scenario severity: read DRAFT-2 inline tags (most scenarios have explicit "BUG: CRITICAL" or "medium" markers in the Failure clauses).

### §2.5 — Phase A completion gate

After 45 files created: `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/ | wc -l` returns 45.

**Stage-state checkpoint:** Write progress note to `comms/2026-05-22-tier-b-iter-1-driver-w1-phase-a-complete.md` summarizing: file count (45 expected), file list, any DRAFT-2 ambiguities surfaced during materialization. Then proceed to Phase B.

## §3 — Phase B: Pre-launch cleanup + test-CEO TUI launch

### §3.1 — Stale-state cleanup

```bash
# Kill any stale livetest-ceo tmux session
tmux kill-session -t livetest-ceo 2>/dev/null || true

# Reap orphan test-ceo sidecars (per livetest-ceo-launch.sh §[5] does this; idempotent if rerun)
# Verify no orphan sidecar processes:
pgrep -af "test-ceo|livetest-ceo" || echo "no orphans"
```

### §3.2 — Launch test-CEO via `livetest-ceo-launch.sh`

```bash
cd /home/claude/Projects/argus-v2-livetest
./bin/livetest-ceo-launch.sh
```

**Per LAUNCH-FLOW.md** the script:
1. Verifies env.sh + daemon alive + root key + no-stale-session + orphan-reap
2. Mints fresh registration token (60s TTL)
3. Spawns `tmux new-session -d -s livetest-ceo`
4. Test-CEO launches `claude --dangerously-load-development-channels server:hermes`
5. Waits 25s for CC bootstrap
6. Injects spawn-prompt via send-keys

### §3.3 — Spawn-prompt customization (CRITICAL — points test-CEO at tier-b/)

Per LAUNCH-FLOW.md §Bring-up sequence, the launch script injects a default spawn-prompt. **MODIFY** the spawn-prompt OR send a follow-up send-keys to point test-CEO at the NEW `scenarios/tier-b/` directory:

```bash
# After launch-script completes its default spawn (or override), send the Tier B directive:
sleep 30  # post-launch settle
tmux send-keys -t livetest-ceo "#SEND-KEYS livetest-ceo Read CLAUDE.md + DRAFT-2 at /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-2.md (READ-ONLY reference); execute scenarios sequentially from /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/ (45 files tier-b-01 through tier-b-45); journal each outcome to test-Aletheia." Enter
```

**Per banked launch-triple-Enter settings dialog discipline** (`feedback_launch_triple_enter_settings_dialog`): if test-CEO pane shows a settings-dialog blocking confirmation post-launch, send 3 Enters (5s+5s+5s) to dismiss BOTH channels-flag dialog AND new settings.json TodoWrite-hook warning. Verify by capture-pane after each Enter.

### §3.4 — Test-CEO read-only access exception note

The default test-CEO is brick-walled per CLAUDE.md §1 (no prod paths). DRAFT-2 at `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-2.md` is **explicitly READ-ONLY** reference (test-CEO reads scenario specs from there; does NOT write to that path).

Test-CEO writes to:
- Livetest state.db + audit.db (via argus-ctl + daemon)
- Test-Aletheia DB (via `mcp__aletheia__write_journal` per livetest CLAUDE.md §5)
- Livetest logs `logs/test-ceo.log`

Test-CEO does NOT write to prod Aletheia, prod state, prod Discord, or prod Hermes.

If this READ-ONLY exception requires CLAUDE.md update (e.g., to add an explicit allow-list entry), surface to PM-Argus — DO NOT modify CLAUDE.md autonomously.

### §3.5 — Phase B completion gate

After test-CEO TUI session ACTIVE + spawn-prompt accepted + first scenario picked up:
- `tmux capture-pane -t livetest-ceo -p | tail -20` shows test-CEO processing
- `tail -f /home/claude/Projects/argus-v2-livetest/logs/test-ceo.log` shows scenario reads

**Stage-state checkpoint:** Write progress note to `comms/2026-05-22-tier-b-iter-1-driver-w1-phase-b-complete.md`. Proceed to Phase C.

## §4 — Phase C: Monitor + capture (long-running)

### §4.1 — Monitoring loop

```bash
# Watch test-CEO progress via tmux + log + Aletheia journal
# Cadence: every 5-10min capture state + log delta + journal entry count

while true; do
  echo "=== $(date) ==="
  tmux capture-pane -t livetest-ceo -p | tail -10
  echo "--- log tail ---"
  tail -5 /home/claude/Projects/argus-v2-livetest/logs/test-ceo.log
  echo "--- journal count ---"
  # Use mcp__aletheia tools or direct sqlite to count journal entries
  sleep 600  # 10min
done
```

**Note:** This loop is for the iter-1 driver worker's own monitoring; the test-CEO is autonomously executing scenarios. The driver does NOT need to drive each scenario manually.

### §4.2 — Stall detection + intervention

If test-CEO appears stalled (pane idle ❯ for >15min without journal progression):
1. Capture-pane to inspect; look for blocking dialog or error
2. If banked launch-triple-Enter settings dialog visible: dismiss with Enters
3. If genuine stall: state-doc + escalate to PM-Argus

If test-CEO crashes (tmux session dies):
1. Capture last-known journal entries
2. Stage-state + ask PM-Argus whether to re-launch (per LAUNCH-FLOW.md re-launch procedure)

### §4.3 — Per-scenario evidence capture

Test-CEO writes evidence per-scenario per CLAUDE.md §3 protocol. Driver doesn't intercept; just observe.

### §4.4 — Phase C completion gate

Test-CEO exits cleanly when all 45 scenarios processed (PASS/FAIL/PARTIAL/SKIP) per CLAUDE.md §6.

OR: PM-Argus signals early termination if a critical blocker surfaces.

## §5 — Phase D: Aggregate iter-1 results

### §5.1 — Pull findings from test-Aletheia

```bash
# List journal entries written by test-CEO (livetest DB)
ALETHEIA_DB_PATH=/home/claude/Projects/argus-v2-livetest/data/aletheia/livetest.db
# Use mcp__aletheia__list_entries with appropriate scope filter OR direct sqlite query
```

### §5.2 — Aggregate into iter-1 results doc

Write `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md` with structure:

```markdown
# Tier B Iter-1 Results

**Driver:** tier-b-iter-1-driver-w1
**Date:** <start - end timestamps>
**Test-CEO session:** livetest-ceo (tmux)
**Scenario suite:** DRAFT-2 @ 8f40c71 — 45 scenarios

## §1 — Aggregate summary

| Outcome | Count | % |
|---|---|---|
| PASS | <N> | <%> |
| FAIL | <N> | <%> |
| PARTIAL | <N> | <%> |
| SKIP | <N> | <%> |

## §2 — Severity-classified findings

### §2.1 — CRITICAL findings (require RFC + 3RG + §13 cycle)
<list per finding with scenario-id + reproduction evidence pointer>

### §2.2 — medium findings (standard PR cycle)
<list per finding>

### §2.3 — low + non-blocker findings
<list per finding>

## §3 — Per-scenario verdict matrix

<45-row table; scenario-id + outcome + severity (if non-PASS) + evidence pointer>

## §4 — Anomalies / unexpected observations

<free-text>

## §5 — Recommendations for iter-N+1

<which scenarios to re-run post-fix; which categories need additional dispatch>
```

### §5.3 — Phase D completion gate

iter-1 results doc landed + PM-Argus notified via §6 §13 surface.

## §6 — §13 surface back to PM-Argus

Write `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-tier-b-iter-1-driver-w1-section-13-surface.md`:

```markdown
# Tier B Iter-1 Driver Worker — §13 Surface

**Worker:** tier-b-iter-1-driver-w1
**Date:** <completion timestamp>
**Status:** iter-1 COMPLETE | iter-1 BLOCKED | iter-1 PARTIAL

## §1 — Outcome summary
<2-3 sentence recap; pointer to iter-1 results doc>

## §2 — Phase A/B/C/D completion confirmation
<each phase: COMPLETE / PARTIAL / BLOCKED + commit refs>

## §3 — Counter-test discipline applied
<verified: 18 counter-tests exercised per DRAFT-2 §6>

## §4 — Sealed disciplines applied
- A5 token-no-log: NO key/session_key bytes in evidence files (shape-only)
- LC-T1 absolute paths
- LC-T14 Aletheia content-claim doctrine
- Strategy 1 dual-prong (test-CEO TUI for integration; worker-calls-CTL for isolated subset)

## §5 — Blockers + escalations
<any blockers needing PM-Argus or CEO escalation>

## §6 — Recommended PM-Argus next steps
<triage CRITICAL + medium findings; dispatch fix workers; iter-2 prep>
```

After surface: send file-pointer to PM-Argus via send-keys per banked SEALED MANDATE (`#SEND-KEYS pm-argus tier-b-iter-1-driver-w1 §13 surface; Read <path>`).

## §7 — Sealed disciplines (apply throughout)

- **A5 token-no-log SEALED:** NEVER capture key/session_key bytes/hash/hex in evidence files; shape-only verification
- **LC-T1 absolute paths:** all file deliverables, all commands referencing files
- **LC-T14 Aletheia content-claim:** if you need to claim a livetest key, read keyfile content + pass content (NOT path)
- **LC-T16 brief-authoring full-consumption-semantics:** when materializing scenarios into `scenarios/tier-b/`, grep-verify each scenario's referenced argus-ctl subcommands exist at install
- **LC-T19 variable rebinding hazard:** when modifying CLAUDE.md or any livetest config (if absolutely required + PM-approved), grep new bindings against existing scope symbols
- **Strategy 1 dual-prong:** test-CEO TUI for default; worker-calls-CTL ONLY for isolated single-surface (e.g., --help, --invalid-flag, cli-exit-codes)
- **Send-keys SEALED:** file-pointer for non-trivial; ≤200 chars one-line; #SEND-KEYS tag
- **PM-Argus commit `-o` discipline:** if you make any git commits, ALWAYS path-restricted via `git commit -o <path>` (never bare `git add + commit`)
- **Worker post-§13 exit DOCTRINE n=3:** after §13 surface delivered, you self-exit (do NOT linger; doctrine banked `feedback_worker_post_section13_lingering_pattern`)

## §8 — Stage-state checkpoints

Write to `/home/claude/Projects/kyle-projects/argus/comms/` with naming:
- `2026-05-22-tier-b-iter-1-driver-w1-phase-a-complete.md`
- `2026-05-22-tier-b-iter-1-driver-w1-phase-b-complete.md`
- `2026-05-22-tier-b-iter-1-driver-w1-phase-c-progress.md` (optional; ~hourly cadence during long monitoring)
- `2026-05-22-tier-b-iter-1-driver-w1-phase-d-complete.md`
- `2026-05-22-tier-b-iter-1-driver-w1-section-13-surface.md` (final)

**If your ctx exceeds 70%:** write pre-compact state doc per banked `feedback_pre_compact_state_doc_doctrine` BEFORE PM-Argus fires /compact.

## §9 — Test-CEO TUI exception cases (per DRAFT-2 §4.2)

Worker-calls-CTL pattern (NOT test-CEO TUI) acceptable for:
- §2.1 `--help` / `--invalid-flag` smoke tests
- §2.2 `cli-clean-exit-codes` exit-code contract verification
- §2.3 single-process bare-CLI invocations

For these specific scenarios, the driver MAY invoke argus-ctl directly + capture evidence (no test-CEO TUI required). Document in iter-1 results which scenarios used which pattern.

All §2.4 / §2.5 / §2.6 / §2.7 scenarios → test-CEO TUI default (REQUIRED for multi-session + auth + contention semantics).

## §10 — Estimated timeline

| Phase | Estimated time |
|---|---|
| §1 Pre-flight | ~5 min |
| §2 Phase A (materialize 45 scenarios) | ~30-60 min (LC-T13 implementation-class velocity multiplier likely; observed-only not targeted) |
| §3 Phase B (launch + spawn-prompt) | ~5-10 min |
| §4 Phase C (monitor + capture) | ~1-3 hr (test-CEO scenario execution; mostly observation) |
| §5 Phase D (aggregate) | ~15-30 min |
| §6 §13 surface | ~10 min |
| **Total worker scope** | ~2-5 hr |

If timeline exceeds 8 hours: state-doc + escalate to PM-Argus.

## §11 — References

- Tier B DRAFT-2: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-2.md` (commit `8f40c71`)
- CEO §13 STAMP: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-verdict-tier-b-draft-2-stamp.md`
- PM-Argus §13 elevation: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-tier-b-draft-2-elevation-to-ceo.md`
- Livetest CLAUDE.md: `/home/claude/Projects/argus-v2-livetest/CLAUDE.md`
- LAUNCH-FLOW: `/home/claude/Projects/argus-v2-livetest/LAUNCH-FLOW.md`
- Existing scenarios template: `/home/claude/Projects/argus-v2-livetest/scenarios/scenario-01-basic-hermes-routing.md`
- Memory: launch-triple-Enter settings dialog (`feedback_launch_triple_enter_settings_dialog`); worker post-§13 exit (`feedback_worker_post_section13_lingering_pattern`); pre-compact state doc doctrine (`feedback_pre_compact_state_doc_doctrine`)

---

— pm-argus brief authoring 2026-05-22 ~02:45 UTC — tier-b-iter-1-driver-w1 sonnet worker; CEO §13 STAMP-authorized iter-1 dispatch
