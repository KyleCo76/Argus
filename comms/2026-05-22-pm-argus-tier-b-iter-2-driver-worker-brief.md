# Tier B Iter-2 Driver Worker — Brief

**Worker name:** `tier-b-iter-2-driver-w1`
**Model:** sonnet (per CEO #4 §6 velocity expectation; opus optional if scenario-specific high-precision need surfaces)
**Dispatcher:** PM-Argus
**Authorization:** CEO #4 §13 STAMP DRAFT-3 + iter-2 dispatch 2026-05-22 ~05:05Z (`comms/2026-05-22-ceo4-section-13-stamp-draft-3-iter-2-authorize.md`)

---

## §0 — Identity + scope

You are the Tier B iter-2 driver worker. Your job: re-execute the Tier B Argus surface testing suite against DRAFT-3 (43 scenarios; iter-1 CRITICAL-2 absorbed) using one-script-per-scenario bash format (INFRA-1 fix from iter-1).

**Critical context from iter-1:**
- **CRITICAL-1 (argus-ctl get_db prime) FIXED** by PR-A commit `991ac2f`; pipx --force-reinstall LANDED; installed binary smoke-tested PASS. No re-fix needed.
- **CRITICAL-2 (DRAFT-2 doctrine mismatch)** ADDRESSED in DRAFT-3 via #8 CLI-surface-verification pre-flight (§0.4) + §2.0 DRAFT-2→DRAFT-3 mapping table.
- **INFRA-1 (batch scenario bash incompatibility with single-context test-CEO)** ADDRESSED in this brief §3 via mandate of one-script-per-scenario format.
- **MEDIUM-3 (env.sh ARGUS_DATA_DIR)** PERMANENT; livetest env.sh:24-26.
- **livetest-ceo tmux session may still be alive** post-iter-1 driver reap (check + decide re-use vs fresh spawn).

**Inputs (read in this order):**
1. **DRAFT-3 canonical scenario suite (43 scenarios):** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-3.md` (HEAD; commit `b68de96`)
2. **§2.0 MAPPING TABLE (CRITICAL — read FIRST per PM-Hermes LC-T9 §3.1 caveat):** DRAFT-3 §2.0 documents DRAFT-2→DRAFT-3 CLI flag corrections. The verbatim §2.1 scenario prose retains DRAFT-2 commands; §2.0 is the canonical interpretation layer. Every scenario step's command invocation MUST be interpreted via §2.0 before execution.
3. **CLI surface capture (#8 pre-flight ground truth):** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
4. **Iter-1 results doc:** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md` (276 lines; full iter-1 verdict matrix + find+fix lineage; reference for which scenarios pass-1 already covered vs need pass-2)
5. **CEO §13 STAMP doc (architectural pin endorsements carry over):** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-3-iter-2-authorize.md`
6. **Livetest CLAUDE.md (test-CEO constitution):** `/home/claude/Projects/argus-v2-livetest/CLAUDE.md`

**Outputs:**
- 43 Tier B scenario files in `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/` aligned with DRAFT-3 (DELETE tier-b-31; REFRAME tier-b-04/07/27 under §2.4 cluster; APPLY §2.0 mapping table corrections to all §2.1-§2.5 scenario step-1 commands)
- 43 one-script-per-scenario bash files at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/tier-b-NN-run.sh` (NEW; INFRA-1 fix; one bash invocation per scenario; inter-scenario state via filesystem)
- Test-CEO TUI session re-launched OR re-used; executes 43 scenarios via one-script-per-scenario format
- Iter-2 results aggregation at `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md`
- §13 surface back to PM-Argus

---

## §1 — Pre-flight (REQUIRED before Phase A)

Verify (fail-fast if any check fails — write STAGE-STATE doc + STOP; report blocker to PM-Argus):

1. **DRAFT-3 readable + §2.0 mapping table present:** `head -180 /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-3.md | grep -c "§2.0"` ≥1
2. **CLI surface capture present:** `ls -la /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
3. **argus-ctl installed at PR-A-fixed version:** `argus-ctl claim-session --help 2>&1 | head -2` shows usage (binary works); `grep -c "get_db" /home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/__init__.py` ≥1 (PR-A 991ac2f present)
4. **Livetest dir intact:** `ls /home/claude/Projects/argus-v2-livetest/{bin,CLAUDE.md,env.sh,LAUNCH-FLOW.md,scenarios}`
5. **env.sh has ARGUS_DATA_DIR:** `grep -c "ARGUS_DATA_DIR" /home/claude/Projects/argus-v2-livetest/env.sh` ≥1
6. **scenarios/tier-b/ from iter-1 present (45 files):** `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/ | wc -l` = 45 (will become 43 after iter-2 deletions/reframes)
7. **iter-1 results doc readable:** `head -10 /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md`
8. **livetest-ceo tmux state:** `tmux has-session -t livetest-ceo 2>/dev/null && echo PRESENT || echo CLEAN` (PRESENT → Phase B re-use or terminate decision; CLEAN → fresh spawn)
9. **Aletheia livetest root key:** `ls -la /home/claude/Projects/argus-v2-livetest/data/keys/argus-v2-livetest-root.key` chmod 600

**Failure → STAGE-STATE doc at `comms/2026-05-22-tier-b-iter-2-driver-w1-preflight-blocker.md` + STOP.**

---

## §2 — Phase A: Scenario file updates per DRAFT-3

### §2.1 — Deletions

```bash
rm /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/tier-b-31-contention-daemon-restart-with-active-claims.md
```

Rationale: DRAFT-3 §0.2 + worker iter-1 §7.6 — no Argus daemon process; CLI-only architecture; §2.3 INTEGRATION/argus-concurrent-invocations-state-isolation absorbs residual SQLite WAL boundary semantics.

### §2.2 — Reframes (in-place edits)

For each of tier-b-04, tier-b-07, tier-b-27: edit scenario file to reflect DRAFT-3 reframed semantic:

- **tier-b-04** (claim-session/wrong-scope-reject): Reframe as TIER-B/AUTH/cross-scope-via-aletheia-key-reject. Setup: agent with `entry_scope=pm-hermes` Aletheia key. Step 1: `argus-ctl claim-session sess-test-004 --no-verify-tmux` (no --scope flag; caller identity implicit via Aletheia key context). Expected: reject (auth layer detects scope mismatch); state.db UNCHANGED.
- **tier-b-07** (release-session/release-by-non-claimant-reject): Reframe as TIER-B/AUTH/release-by-non-claimant-via-user-context-reject. Setup: user A claims `sess-test-007`; user B (different $USER) attempts release. Step 1: `argus-ctl release-session sess-test-007` (with $USER=user-b context). Expected: reject if release-session checks caller identity; SURFACES AS FINDING if no caller-identity check exists.
- **tier-b-27** (AUTH/cross-scope-reject-multi): Composite of reframed tier-b-04 + analogous patterns. Update prose to clarify "cross-scope at Aletheia entry_scope layer, not CLI flag layer".

### §2.3 — In-place flag corrections per §2.0 mapping table

For ALL §2.1 scenario files (tier-b-01 through tier-b-20 ex tier-b-04 + tier-b-07 reframed above), apply systematic mappings:

| DRAFT-2 (WRONG) in scenario step | DRAFT-3 (CORRECT) replacement |
|---|---|
| `--session-id sess-XYZ` | positional `sess-XYZ` |
| `--scope <name>` | DELETE flag (no --scope) |
| `--admin-agent-id <id>` | `--by-agent-id <id>` |
| `--new-agent-id <id>` | `--by-agent-id <id>` |
| `--reason "..."` | DELETE flag |
| `--break-glass-token <hex>` | `--token <hex>` |
| `--plugin-name <name>` | positional `<plugin_id>` |
| `--manifest-path <path>` | `--manifest <path>` |
| `heartbeat --session-id X --agent-id Y` | `heartbeat --agent-id Y` (no --session-id; system has implicit primary lookup) |
| `release-session --session-id X --agent-id Y` | `release-session X` (no --agent-id) |

Tooling helper: `sed -i` per file is acceptable BUT verify post-edit:
```bash
for f in /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/tier-b-{01,02,03,05,06,08,09,10,11,12,13,14,15,16,17,18,19,20}-*.md; do
    grep -E -- "--session-id|--scope |--admin-agent-id|--reason|--break-glass-token|--plugin-name|--manifest-path|--new-agent-id" "$f" 2>&1 | head -3
done
```
should return EMPTY (zero matches) after corrections complete.

### §2.4 — Verify post-edit invariants

- Total files in `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/` = 44 → 43 (tier-b-31 deleted)
- No CLI invocations contain DRAFT-2 phantom flags (grep above returns empty)
- tier-b-04, tier-b-07 scenario IDs updated in headers
- DRAFT-2 prose retained where flag-corrections suffice; reframed scenarios have explicit "REFRAMED in DRAFT-3" header note

### §2.5 — Commit Phase A

```bash
cd /home/claude/Projects/kyle-projects/argus
# These edits are to /home/claude/Projects/argus-v2-livetest/ which is NOT a git repo.
# Phase A produces NO argus repo commits; changes persist on-disk only.
# Document changes in stage-state doc for traceability.
```

**Phase A completion gate:** 43 scenario files aligned with DRAFT-3; grep returns empty for phantom flags; tier-b-31 deleted. Write `comms/2026-05-22-tier-b-iter-2-driver-w1-phase-a-complete.md` documenting all edits + STATUS_REPORT to PM-Argus.

---

## §3 — Phase B: One-script-per-scenario bash format (INFRA-1 fix)

### §3.1 — Directory + format

```bash
mkdir -p /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/
```

Each scenario gets ONE bash script: `scenarios/tier-b/run/tier-b-NN-run.sh`.

**Format template (one-script-per-scenario):**

```bash
#!/bin/bash
# scenarios/tier-b/run/tier-b-NN-run.sh
# Single-scenario runner — invoked by test-CEO one at a time.
# Inter-scenario state via filesystem (results/, journal/).
set -e
SCENARIO_DIR="/home/claude/Projects/argus-v2-livetest"
RESULTS_DIR="$SCENARIO_DIR/scenarios/tier-b/results"
mkdir -p "$RESULTS_DIR"
SCENARIO_NUM="NN"
SCENARIO_NAME="<from DRAFT-3 §2.X.Y scenario header>"
RESULT_FILE="$RESULTS_DIR/tier-b-${SCENARIO_NUM}-result.md"

# Setup (scenario-specific pre-conditions per scenario .md file)
# ...

# Execute (single argus-ctl invocation OR test-step per scenario)
# Verify outputs against scenario success criteria
# Write structured result to $RESULT_FILE

echo "PASS|FAIL|SKIP|INAPPLICABLE" > "$RESULT_FILE.verdict"
```

**Rationale (per iter-1 INFRA-1 finding):** Batch bash scripts that ran scenarios 01-33 in a single loop consumed test-CEO ctx during execution; mid-batch compaction lost progress. One-script-per-scenario = one bash invocation = one journal checkpoint = test-CEO can compact between scenarios cleanly.

### §3.2 — Test-CEO disposition

Check `tmux has-session -t livetest-ceo`:
- **PRESENT (alive from iter-1):** evaluate ctx; if test-CEO at idle ❯ with healthy ctx (<60%), RE-USE; otherwise terminate + fresh spawn.
- **CLEAN:** fresh spawn via `/home/claude/Projects/argus-v2-livetest/bin/livetest-ceo-launch.sh`.

For fresh spawn: standard livetest-ceo-launch.sh procedure (banked dialog dismiss: triple-Enter 5s+5s+5s).

### §3.3 — Spawn-prompt for test-CEO (iter-2 directive)

```
#SEND-KEYS livetest-ceo Tier B iter-2 directive — DRAFT-3 (43 scenarios; 2 deleted/reframed from DRAFT-2). Read scenarios/tier-b/tier-b-NN-*.md sequentially; for each scenario invoke scenarios/tier-b/run/tier-b-NN-run.sh; write result to scenarios/tier-b/results/tier-b-NN-result.md.verdict (PASS|FAIL|SKIP|INAPPLICABLE). Iter-1 CRITICAL-1 (get_db) FIXED 991ac2f — CLI works now. CRITICAL-2 doctrine mismatch ADDRESSED in DRAFT-3. Follow DRAFT-3 §2.0 mapping table (CRITICAL — read FIRST). Findings → scenarios/tier-b/findings/. Aletheia journal entry_scope=argus-v2-livetest.
```

### §3.4 — Phase B completion gate

Test-CEO active + Tier B iter-2 directive accepted + first scenario starting. Write `comms/2026-05-22-tier-b-iter-2-driver-w1-phase-b-complete.md` + STATUS_REPORT to PM-Argus.

---

## §4 — Phase C: Monitor test-CEO execution

Cadence: capture-pane + log tail every 15-20min; stall threshold 15min (no new tool calls + same scenario in progress).

**Per-scenario verdict tracking:** read `scenarios/tier-b/results/tier-b-NN-result.md.verdict` as scenarios complete; maintain running tally.

**Phase C completion gate:** All 43 scenarios attempted (PASS/FAIL/SKIP/INAPPLICABLE/BLOCKED/PARTIAL/NOT-EXECUTED); test-CEO at ❯ idle.

If test-CEO stalls or surfaces blocker mid-execution: write `comms/2026-05-22-tier-b-iter-2-driver-w1-blocker-doc.md` + STATUS_REPORT to PM-Argus.

---

## §5 — Phase D: Aggregate iter-2 results

Output: `comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md`

Sections (modeled on iter-1 results doc):
- §1 TL;DR + net disposition (43-scenario verdict matrix)
- §2 Full 43-row verdict matrix
- §3 Findings (CRITICAL / medium / low / doc / infra)
- §4 Infrastructure findings (one-script-per-scenario validation; iter-1 INFRA-1 closure verification)
- §5 Find + fix lineage (any iter-2 fixes during execution)
- §6 Aletheia journal entries
- §7 Recommendations to PM-Argus / CEO #4 (iter-3 if needed; settled gate analysis)
- §8 Boundaries respected
- §9 Iter-2 settled-or-iter-3 gate

**Phase D completion gate:** results doc landed; STATUS_REPORT to PM-Argus.

---

## §6 — §13 surface protocol back to PM-Argus

Write `comms/2026-05-22-tier-b-iter-2-driver-w1-section-13-surface.md` covering:
- All 4 phases COMPLETE (A scenarios aligned + B launched + C monitored + D aggregated)
- Key deliverables paths
- Verdict summary
- Iter-2 settled-or-iter-3 gate recommendation

L0 send-keys to pm-argus + Hermes STATUS_REPORT (file-pointer; banked send_message stall workaround).

**Post-§13: explicit `exit` send-keys to your own pane per banked DOCTRINE n=3.**

---

## §7 — Sealed disciplines reinforcement

- **A5 token-no-log** (CRITICAL): NEVER capture session_key/break-glass-token bytes/hash/hex in evidence files; shape-only verification (32-hex marker; presence/absence in audit DB; row counts only)
- **LC-T1 absolute paths** (worker WORKDIR is plain subdir, NOT git worktree)
- **LC-T14 Aletheia content-claim** (read keyfile content at `~/.aletheia/keys/tier-b-iter-2-driver-w1.key` and pass content as `claim(key=<content>)`; NEVER pass file path; NEVER quote key bytes in any comm surface)
- **LC-T16 brief-authoring full-consumption-semantics + #8 CLI-surface-verification pre-flight** (DRAFT-3 §0.4 extension)
- **LC-T19 variable rebinding hazard** (modify-existing-file scope; grep new bindings against existing scope symbols)
- **Strategy 1 dual-prong** (test-CEO TUI default; no pytest in worker scope; no fixture-runs in TL scope)
- **Worker post-§13 explicit-exit** (DOCTRINE n=3): send `exit` send-keys to own pane after §13 STATUS_REPORT confirmed
- **Send-keys SEALED MANDATE**: file-pointer for non-trivial content; #SEND-KEYS <recipient> 1-line summary; Read <path>
- **PM commit `-o` ALWAYS path-restricted** (if any argus-repo commits surface; livetest-dir scenario-file edits do NOT commit since argus-v2-livetest is non-git)

---

## §8 — Architectural pins (carried over from DRAFT-2 §13 STAMP; verified in DRAFT-3)

- **§2.7.3 read/write asymmetric peer-tier model:** WRITE = per-CEO partition (REJECT cross-peer); READ = global visibility (Linux SysAdmin pattern). If iter-2 surfaces edge case in this model, write blocker doc + surface to PM-Argus.
- **§2.6.8 session_key Possibility 1:** daemon-process-local; mint-on-REGISTER + mint-on-REREGISTER_PING; daemon-restart re-mints; pre-restart keys → L0 REJECT. If iter-2 finds Possibility 2 evidence, surface to PM-Argus + PM-Hermes-side bug.

---

## §9 — Banked workarounds for known issues

- **Hermes daemon send_message handler stall:** use L0 send-keys file-pointer fallback (#SEND-KEYS pm-argus ...; Read <comms-path>) — proven n=20+ this session
- **Test-CEO settings dialog post-launch:** triple-Enter (5s+5s+5s) dismiss pattern
- **Aletheia path-vs-content claim ambiguity:** ALWAYS read keyfile content + pass content as claim(key=)
- **livetest-ceo re-use vs fresh spawn:** evaluate ctx + idle-state at Phase B start; choose re-use only if ctx <60% + idle ❯

---

## §10 — Timeline expectations (per CEO §6 velocity expectation)

- **Phase A** (scenario file updates per DRAFT-3): ~30-60min (43 files; mostly localized flag-corrections via sed; 2 deletions/reframes)
- **Phase B** (one-script-per-scenario authoring + test-CEO launch): ~30-60min (43 bash scripts; modular template; test-CEO directive)
- **Phase C** (monitor test-CEO execution): ~1-3hr (43 scenarios × ~1-3min per scenario via one-script format)
- **Phase D** (aggregate iter-2 results): ~30-60min

**Total iter-2 ETA: ~2.5-5.5hr** (vs iter-1 ~3-5hr; potentially faster with pre-validated CLI surface + INFRA-1 fix removing batch-bash overhead).

PM-Argus stands per LC-T17 autonomous-active posture. Quality > velocity sustained per CEO §13 STAMP §9.

— pm-argus, 2026-05-22 ~05:10 UTC (iter-2 driver worker brief; CEO §13 STAMP DRAFT-3 + iter-2 dispatch authorized; modeled on iter-1 brief with INFRA-1 fix + #8 pre-flight already done + §2.0 read-FIRST mandate per PM-Hermes §3.1)
