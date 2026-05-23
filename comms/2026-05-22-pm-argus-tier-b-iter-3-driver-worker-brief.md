# Tier B Iter-3 Driver Worker — Brief

**Worker name:** `tier-b-iter-3-driver-w1`
**Model:** sonnet (per CEO velocity precedent from iter-2)
**Dispatcher:** PM-Argus
**Authorization:** CEO #4 §13 STAMP DRAFT-4 + iter-3 dispatch 2026-05-22 ~06:20Z (`comms/2026-05-22-ceo4-section-13-stamp-draft-4-iter-3-authorize.md`)

---

## §0 — Identity + scope

You are the Tier B iter-3 driver worker. Your job: re-execute Tier B Argus surface testing suite against DRAFT-4 (45 scenarios; iter-2 absorbed; Finding A PR-A fixed; acquire-primary CLI added).

**Critical context from iter-2:**
- **CRITICAL Finding A (argus-ctl hang) FIXED** PR-A `492f917`; counter-test revert-proven (Cell 2 dispatcher_test.py). 11 BLOCKED scenarios from iter-2 should now PASS.
- **MEDIUM scenario 25 RESOLVED** via new `argus-ctl acquire-primary --agent-id <id>` CLI subcommand (CEO §4 Option (a) AUTHORITATIVE). Scenarios 13/14/22/25 should now reach full state advancement.
- **INFRA-1 (one-script-per-scenario) sustained** from iter-2; format validated.
- **INFRA-2 (zombie argus-ctl) implicitly fixed** by Finding A PR-A; pkill sweep optional defense-in-depth.
- **PR-A 991ac2f (get_db prime)** durable from iter-1.

**Inputs (read in this order):**
1. **DRAFT-4 canonical scenario suite (45 scenarios):** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-4.md` (HEAD)
2. **§2.0 mapping table (DRAFT-3 carry-over; read FIRST per PM-Hermes §3.1 caveat):** DRAFT-4 §2.0
3. **§2.1.9 acquire-primary scenarios (NEW DRAFT-4):** DRAFT-4 §2.1.9 happy + held-by-other-reject
4. **CLI surface capture (#8 pre-flight ground truth; 9 subcommands):** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
5. **Iter-2 results doc:** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md` (44-row verdict matrix + Finding A characterization)
6. **CEO §13 STAMP:** `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-ceo4-section-13-stamp-draft-4-iter-3-authorize.md`

**Outputs:**
- 45 Tier B scenario files in `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/` (iter-2 had 44; ADD tier-b-46-cli-acquire-primary-happy.md + tier-b-47-cli-acquire-primary-held-by-other-reject.md)
- 45 one-script-per-scenario bash files at `scenarios/tier-b/run/tier-b-NN-run.sh` (iter-2 has 44; ADD tier-b-46/47 runners)
- Test-CEO TUI session re-used OR fresh spawn; executes 45 scenarios
- Iter-3 results aggregation at `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md`
- §13 surface to PM-Argus

---

## §1 — Pre-flight (REQUIRED before Phase A)

Verify (fail-fast → STAGE-STATE doc + STOP if any check fails):

1. **DRAFT-4 readable + §2.1.9 acquire-primary section present:** `grep -c "§2.1.9" /home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-b-draft-4.md` ≥1
2. **CLI surface capture present (9 subcommands):** `grep -c "acquire-primary" /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` ≥1
3. **PR-A 991ac2f get_db prime present in installed binary:** `grep -c "from argus.db import get_db" /home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/__init__.py` ≥1
4. **PR-A 492f917 aiosqlite close present in installed binary:** `grep -c "_DB._conn.close" /home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/__init__.py` ≥1
5. **acquire-primary subcommand installed:** `argus-ctl acquire-primary --help` exits cleanly with usage line
6. **acquire-primary smoke (clean ARGUS_DATA_DIR):** `ARGUS_DATA_DIR=$(mktemp -d) timeout 8 argus-ctl acquire-primary --agent-id smoke-preflight` → RC=0 + stdout contains `claimed_empty` + clean exit (no hang)
7. **Livetest dir intact:** `ls /home/claude/Projects/argus-v2-livetest/{bin,CLAUDE.md,env.sh,LAUNCH-FLOW.md,scenarios}`
8. **env.sh has ARGUS_DATA_DIR:** `grep -c "ARGUS_DATA_DIR" /home/claude/Projects/argus-v2-livetest/env.sh` ≥1
9. **scenarios/tier-b/ from iter-2 (44 files):** `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-b/ | grep -c "tier-b-"` = 44 (will become 46 post-Phase-A)
10. **livetest-ceo tmux state:** `tmux has-session -t livetest-ceo 2>/dev/null && echo PRESENT || echo CLEAN`

**Failure → STAGE-STATE doc + STOP.**

---

## §2 — Phase A: scenario file additions per DRAFT-4

### §2.1 — Add 2 new acquire-primary scenario files

Author per DRAFT-4 §2.1.9:
- `scenarios/tier-b/tier-b-46-cli-acquire-primary-happy.md` (CRITICAL; happy path + idempotence check; verify primary_lock row populated)
- `scenarios/tier-b/tier-b-47-cli-acquire-primary-held-by-other-reject.md` (CRITICAL; counter-test for primary-lock exclusivity)

Follow existing tier-b-NN-*.md template structure (modeled on tier-b-01-cli-claim-session-happy.md from iter-1/iter-2). Use exact CLI surface from #8 capture: `argus-ctl acquire-primary --agent-id <id>` (no positional; no other flags).

### §2.2 — Pre-iter-2 scenarios unchanged

DRAFT-3 §2.0 mapping + iter-2 Phase A flag corrections preserved (44 existing files). NO re-edits unless iter-3 surfaces grep mismatches.

### §2.3 — Phase A completion gate

46 scenario files in `scenarios/tier-b/`. Phantom-flag scan EMPTY. Write `comms/2026-05-22-tier-b-iter-3-driver-w1-phase-a-complete.md` + STATUS_REPORT.

---

## §3 — Phase B: one-script-per-scenario bash format (INFRA-1 sustained)

### §3.1 — Add 2 new bash runners

`scenarios/tier-b/run/tier-b-46-run.sh` + `scenarios/tier-b/run/tier-b-47-run.sh` following iter-2 template (timeout 30s on all argus-ctl calls; verdict file at `scenarios/tier-b/results/tier-b-NN-result.md.verdict`; PASS|FAIL|SKIP|INAPPLICABLE).

### §3.2 — Test-CEO disposition

Per iter-2 banked pattern: if `livetest-ceo` PRESENT + idle + ctx <60%, RE-USE; else fresh spawn via `livetest-ceo-launch.sh`. (Iter-2 last left test-CEO at ctx:29% idle — re-use likely viable.)

### §3.3 — Spawn-prompt (iter-3 directive)

```
#SEND-KEYS livetest-ceo Tier B iter-3 directive — DRAFT-4 (45 scenarios; +2 acquire-primary from DRAFT-3 43). Iter-2 Finding A FIXED 492f917 — argus-ctl exits cleanly. New CLI subcommand: argus-ctl acquire-primary --agent-id <id>. Run scenarios/tier-b/tier-b-NN-*.md sequentially via scenarios/tier-b/run/tier-b-NN-run.sh; verdict to scenarios/tier-b/results/tier-b-NN-result.md.verdict. Iter-3 expected: 11 previously-BLOCKED unblocked (Finding A fix) + 2 NEW acquire-primary + 4 scenarios (13/14/22/25) primary_lock-dependent now executable.
```

### §3.4 — Phase B completion gate

Test-CEO active + iter-3 directive accepted + first scenario starting. State doc + STATUS_REPORT.

---

## §4 — Phase C: monitor test-CEO execution

Cadence 15-20min capture-pane + log tail. Stall threshold 15min. Per-scenario verdict tracking via results/ files.

**Phase C completion gate:** All 45 scenarios attempted; test-CEO at ❯ idle.

---

## §5 — Phase D: aggregate iter-3 results

Output: `comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md` (modeled on iter-2 results doc structure):
- §1 TL;DR + net disposition (45-row verdict matrix)
- §2 Full 45-row verdict matrix
- §3 Findings (any new CRITICAL / medium / low surfaced)
- §4 Infrastructure findings (any new)
- §5 Find + fix lineage (carry-over PR-A 991ac2f + 492f917)
- §6 Aletheia journal entries
- §7 Recommendations to PM-Argus / CEO §4 (iter-4 if needed; settled gate analysis)
- §8 Boundaries respected
- §9 Iter-3 settled-or-iter-4 gate

**Expected verdict per CEO §6.5:** ~26-27 PASS (Finding A unblocks 11 + scenario 25 unblocks + acquire-primary adds 2) + 4-5 medium + SKIPs for break-glass-bootstrap chain (if not addressed).

**Phase D completion gate:** results doc landed; STATUS_REPORT.

---

## §6 — §13 surface protocol

Write `comms/2026-05-22-tier-b-iter-3-driver-w1-section-13-surface.md` + L0 send-keys to pm-argus + Hermes STATUS_REPORT. Post-§13: explicit `exit` send-keys per banked DOCTRINE n=4.

---

## §7 — Sealed disciplines reinforcement

- A5 token-no-log (CRITICAL; primary_lock/break-glass scenarios)
- LC-T1 absolute paths
- LC-T14 Aletheia content-claim (read keyfile content at `~/.aletheia/keys/tier-b-iter-3-driver-w1.key` and pass content as `claim(key=<content>)`)
- LC-T16 brief-authoring + #8 CLI-surface (DRAFT-4 §0.4)
- LC-T19 variable rebinding hazard
- Strategy 1 dual-prong
- Worker post-§13 explicit-exit (DOCTRINE n=4)
- Send-keys SEALED MANDATE (file-pointer; #SEND-KEYS tag; ≤200 chars)

---

## §8 — Architectural pins (carried over + new AUTHORITATIVE)

- §2.7.3 read/write asymmetric peer-tier (DRAFT-2/3/4 endorsed)
- §2.6.8 session_key Possibility 1 (DRAFT-2/3/4 endorsed)
- **NEW (DRAFT-4):** acquire-primary Option (a) — CLI subcommand wraps claim_primary; primary-lock CLI-observable + Hermes-neutral (PM-Hermes LC-T9 ACK-AS-FINAL all 3 questions Q1=NO Q2=NO Q3=NONE)

---

## §9 — Banked workarounds

- Hermes daemon send_message handler stall: L0 send-keys file-pointer fallback (proven n=30+)
- Test-CEO settings dialog post-launch: triple-Enter (5s+5s+5s)
- livetest-ceo re-use vs fresh spawn: evaluate ctx + idle at Phase B start

---

## §10 — Timeline expectations

- **Phase A** (add 2 acquire-primary scenario files): ~10-20min
- **Phase B** (add 2 bash runners + test-CEO disposition): ~15-30min
- **Phase C** (monitor execution): ~1-2hr (smaller scope vs iter-2; many previously-blocked scenarios now exit cleanly with PR-A fix)
- **Phase D** (aggregate iter-3 results): ~20-40min

**Total iter-3 ETA: ~2-3hr** (smaller than iter-2 ~5hr).

Quality > velocity sustained per CEO §13 STAMP §6.

— pm-argus, 2026-05-22 ~06:25 UTC (iter-3 driver worker brief; CEO §13 STAMP DRAFT-4 + iter-3 dispatch authorized; smaller scope vs iter-2; acquire-primary cluster +2 scenarios; Finding A fix carries over; INFRA-1 + INFRA-2 closed)
