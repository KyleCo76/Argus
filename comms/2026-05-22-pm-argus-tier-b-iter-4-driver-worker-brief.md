# Worker Brief — tier-b-iter-4-driver-w1

**Parent:** pm-argus
**Type:** sonnet WORKER (driver class)
**Authorization:** CEO #4 §13 STAMP DRAFT-5 + iter-4 contingent-authorize (`comms/2026-05-22-ceo4-section-13-stamp-draft-5-iter-4-authorize.md`)
**Pre-condition:** ✓ tier-b-iter-4-test-infra-w1 §13 LANDED (commit 1de80a6; livetest dir) + ✓ tier-b-iter-4-break-glass-bootstrap-w1 §13 LANDED (commit 535df07; argus repo)
**Mission:** Re-execute Tier B DRAFT-5 surface testing suite (47 scenarios; +2 mint-break-glass cluster). Target ~25-27 PASS post-fix-queue. ~2hr scope.

---

## §0 — Identity + iter-3 → iter-4 delta context

### §0.1 — Predecessor disposition

Iter-3 closed: 19P / 8F / 1FINDING / 8SKIP / 10NE / 0BLOCKED. Iter-4 absorbs iter-3 findings via fix-queue:

| Finding | Disposition | Iter-4 expected impact |
|---|---|---|
| F-iter3-1 (claim-session RC=0 cross-claimant) | DRAFT-5 §2.8 silent-idempotency contract elected; **tier-b-02 verdict re-classify** | scenario 02 FAIL → PASS under new criteria |
| F-iter3-2 (run-script gaps 13/24/25) | CLOSED by test-infra-w1 commit 1de80a6 | scenarios 13/24/25 FAIL → PASS (smoke-verified) |
| F-iter3-3 (manifest schema 15/17) | CLOSED by test-infra-w1 commit 1de80a6 | scenarios 15/17 FAIL → PASS **iff daemon-up** |
| F-iter3-4 (break-glass first-mint) | CLOSED by break-glass-bootstrap-w1 commit 535df07 (mint-break-glass CLI) | scenarios 08/10/19/29 SKIP → PASS |
| F-iter3-5 (scenario 12 auth ordering) | CLOSED by test-infra-w1 commit 1de80a6 | scenario 12 FAIL → PASS (smoke-verified) |

### §0.2 — New scenarios (DRAFT-5)

| ID | Type | Severity |
|---|---|---|
| tier-b-48 | CLI/mint-break-glass/happy | CRITICAL |
| tier-b-49 | CLI/mint-break-glass/active-exists-reject | CRITICAL (counter-test) |

### §0.3 — Infrastructure dependency (CRITICAL)

**Argus daemon (supervisor) MUST be running** for scenarios 15/17/32/33 (upgrade-plugin + rollback-plugin). livetest-ceo standard bootstrap starts the daemon as part of LAUNCH-FLOW.md; if RE-USING existing livetest-ceo, verify daemon-up at Phase B start.

Banked from test-infra-w1 results §3: RC=3 "no supervisor" = daemon not running; RC=2 "invalid manifest" = daemon running but schema rejected. Iter-4 must achieve RC=0 (daemon-up + valid manifest).

---

## §1 — Pre-flight (12 checks; fail-fast → STAGE-STATE doc + STOP)

1. **Brief readable:** This file exists + readable
2. **DRAFT-5 readable:** `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md` exists
3. **CEO STAMP readable:** `comms/2026-05-22-ceo4-section-13-stamp-draft-5-iter-4-authorize.md` exists
4. **Iter-3 results readable:** `comms/2026-05-22-pm-argus-argus-surface-iter-3-results.md` exists
5. **Worker §13 results readable:** `comms/2026-05-22-pm-argus-iter-4-test-infra-w1-results.md` + `comms/2026-05-22-pm-argus-iter-4-break-glass-bootstrap-w1-results.md` both exist
6. **PR-A 991ac2f get_db prime installed:** `grep -q "get_db" /home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/__init__.py`
7. **PR-A 492f917 aiosqlite close installed:** verify `_DB._conn.close()` or equivalent in installed `__init__.py`
8. **acquire-primary CLI installed:** `argus-ctl acquire-primary --help` exits cleanly
9. **mint-break-glass CLI installed (NEW DRAFT-5):** `argus-ctl mint-break-glass --help` exits cleanly + shows `--by-agent-id`
10. **Livetest run scripts present:** 47 scripts (01-30, 32-47); +2 needed for 48/49 (this brief Phase A)
11. **Livetest env.sh sources ARGUS_DATA_DIR:** `cat /home/claude/Projects/argus-v2-livetest/env.sh | grep ARGUS_DATA_DIR`
12. **Aletheia bootstrap-eligible:** keyfile at `~/.aletheia/keys/tier-b-iter-4-driver-w1.key` mode 0600

---

## §2 — Phase A: CLI surface re-capture + scenario file authoring

### §2.1 — Update CLI surface capture (10 subcommands)

Run all 10 subcommand `--help` invocations + persist:
```bash
{
  echo "=== argus-ctl --help ==="
  argus-ctl --help
  for sub in claim-session release-session force-release-primary reclaim-session heartbeat upgrade-plugin rollback-plugin rotate-break-glass acquire-primary mint-break-glass; do
    echo ""
    echo "=== argus-ctl $sub --help ==="
    argus-ctl $sub --help
  done
} > /home/claude/Projects/kyle-projects/argus/comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt
```

Overwrite the existing 8-subcommand capture file with new 10-subcommand capture.

### §2.2 — Author tier-b-48 + tier-b-49 scenario files

In `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/`:

**tier-b-48-cli-mint-break-glass-happy.md** — mirror tier-b-46 acquire-primary-happy structure. Pass criteria per DRAFT-5 §2.1.10:
- Setup: `DELETE FROM break_glass_tokens; rm -f /etc/argus/break-glass.token`
- Action: `argus-ctl mint-break-glass --by-agent-id test-admin`
- Pass: RC=0; stdout `token created (id=<N>)`; break_glass_tokens row count == 1 with rotated_out_at=NULL; TOKEN_FILE_PATH exists with mode 0400
- **A5 SEALED:** id + timestamps + file mode shape only; NEVER capture sha256_hash bytes/plaintext

**tier-b-49-cli-mint-break-glass-active-exists-reject.md** — counter-test:
- Setup: mint a token first (pre-condition)
- Action: `argus-ctl mint-break-glass --by-agent-id test-admin-2` (different caller; should reject)
- Pass: RC=1; stderr contains `active break-glass token already exists`; break_glass_tokens row count == 1 UNCHANGED; sha256_hash UNCHANGED; TOKEN_FILE_PATH UNCHANGED

### §2.3 — Author tier-b-48 + tier-b-49 run scripts

In `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/run/`:

**tier-b-48-run.sh** + **tier-b-49-run.sh** — mirror tier-b-46/47 run script structure (preamble, setup, action, verdict logic, result file, cleanup).

CRITICAL — A5 SEALED: scripts MUST NOT echo sha256_hash bytes or token plaintext. Only id + RC + row counts + file mode shape.

CRITICAL: cleanup section MUST `DELETE FROM break_glass_tokens; rm -f /etc/argus/break-glass.token` post-test.

### §2.4 — tier-b-02 verdict re-classify (DRAFT-5 §2.8 silent-idempotency)

Update `tier-b-02-run.sh` pass criteria per DRAFT-5 §2.8:
- OLD criteria (iter-3 FAIL): RC≠0 on cross-claimant
- NEW criteria (iter-4 PASS): RC=0 + stdout contains `by=<original_claimant>` AND `<original_claimant>` ≠ `<attacker_arg>`; state.claimed_sessions row UNCHANGED

Modify the verdict logic in tier-b-02-run.sh accordingly. Document the criteria change as inline comment with `# DRAFT-5 §2.8 silent-idempotency` annotation.

### §2.5 — Phase A complete

Verify:
- CLI surface capture updated (10 subcommands)
- tier-b-48 + tier-b-49 scenario files + run scripts authored (chmod +x)
- tier-b-02-run.sh updated for silent-idempotency criteria
- 49 run scripts total (47 pre + 2 new); tier-b-31 still deleted = 48 executable scenarios

Write Phase A state doc + STATUS_REPORT.

---

## §3 — Phase B: Test-CEO disposition + iter-4 directive

### §3.1 — Test-CEO disposition

Probe `livetest-ceo` tmux window:
- IF PRESENT + idle ❯ + ctx <60% → **RE-USE** (banked pattern; saves spawn cost)
- ELSE → fresh spawn via `bin/livetest-ceo-launch.sh`

CRITICAL: Verify argus daemon is RUNNING in livetest-ceo session before directive send. If daemon NOT running, restart via standard LAUNCH-FLOW.md procedure OR fresh spawn livetest-ceo (its bootstrap starts daemon).

### §3.2 — Iter-4 directive to livetest-ceo

**MANDATE (post-iter-4 banking — PARENT-class doctrine; banked from iter-4 phantom-execution incident):** After send-keys directive, ALWAYS fire explicit Enter send-keys + pane-probe to confirm directive accepted (visible skill load OR Read tool fire OR prompt buffer cleared). Otherwise directive sits unfired in test-CEO prompt buffer.

Send tmux send-keys directive (≤300 chars; file-pointer pattern):

```
#SEND-KEYS livetest-ceo TIER-B-ITER-4 EXEC — 48 scenarios (tier-b-01..30, 32..47, 48, 49; skip tier-b-31). All fixes landed: F-iter3-2/-3/-4/-5 closed. New: mint-break-glass (tier-b-48/49). tier-b-02 re-classify per DRAFT-5 §2.8 (silent-idempotency PASS). Read: scenarios/tier-b/results/ITER-4-DIRECTIVE.md
```

Author `ITER-4-DIRECTIVE.md` in livetest results dir with full execution context.

### §3.3 — Phase B complete

Verify livetest-ceo actively processing directive. Write Phase B state doc + STATUS_REPORT.

---

## §4 — Phase C: Monitor execution

- Cadence: 15-20min capture-pane + verdict file checks
- Stall threshold: 15min
- Expected duration: ~1-2hr (48 scenarios; all PR-A fixes durable; should be fast-path)
- Track verdicts at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-b/results/tier-b-NN-result.md.verdict`
- Watch for any new findings (NOT-EXPECTED at this stage given iter-3 absorption)

If new finding surfaces (likely medium/low):
- Document inline
- Do NOT pause execution unless CRITICAL
- Aggregate at Phase D

---

## §5 — Phase D: Aggregate iter-4 results

Write: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-argus-surface-iter-4-results.md`

Structure (modeled on iter-3 results doc):
- §1 TL;DR + net disposition (PASS/FAIL/FINDING/SKIP/NE/BLOCKED tally)
- §2 Full 48-row verdict matrix (iter-3 col + iter-4 col + change notes)
- §3 Findings (CRITICAL / Medium / Low) — likely 0-2 new
- §4 Infrastructure findings (INFRA-1/2/3 status)
- §5 Find-and-fix lineage (iter-3 → iter-4 fixes landed)
- §6 Aletheia journal entries
- §7 Recommendations to PM-Argus / CEO §4
- §8 Boundaries respected (A5 SEALED preserved; no prod Hermes contact)
- §9 Settled-or-iter-5 gate
- §10 Deliverables

### §5.1 — Expected iter-4 outcome per DRAFT-5 §8.3

| Bucket | Expected |
|---|---|
| PASS | ~25-27 |
| FAIL | ~1-2 |
| FINDING | ~0-1 |
| SKIP | ~4 |
| NOT-EXECUTED | 10 |
| BLOCKED | 0 |

---

## §6 — §13 surface protocol

Send §13 STATUS_REPORT to pm-argus (Hermes file-pointer; L0-fallback if daemon stalled):
```
§13 SURFACE tier-b-iter-4-driver-w1 — Iter-4 COMPLETE: <P>P/<F>F/<FIND>FINDING/<S>SKIP/<NE>NE/<B>BLOCKED. <N> new findings (severity). Full results: comms/2026-05-22-pm-argus-argus-surface-iter-4-results.md
```

Write §13 surface doc: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-tier-b-iter-4-driver-w1-section-13-surface.md`.

Worker post-§13 explicit exit: send `tmux send-keys -t claude:tier-b-iter-4-driver-w1 'exit' Enter` to own pane after STATUS_REPORT confirmed.

---

## §7 — Sealed disciplines

- **LC-T1:** Absolute paths throughout
- **LC-T14:** Aletheia content-claim (read keyfile content; pass as `claim(key=<content>)`; NEVER quote bytes)
- **LC-T16:** Verify full consumption semantics of inline TOML/code/scripts BEFORE writing (banked from test-infra-w1 + bootstrap-w1 catching 4 brief errors)
- **LC-T5:** Verify schemas in code-snippets pre-write
- **A5 SEALED:** NEVER capture session_key/break-glass-token bytes/hash/hex; shape-only verification
- **PM commit -o flag pattern:** Use `git add <explicit paths>` not `-A`; commit only listed files
- **Worker post-§13 explicit exit DOCTRINE n=7+**
- **Strategy 1 dual-prong:** No pytest. No fixture-runs. Direct test-CEO TUI only.
- **INFRA-1 sustained:** One-script-per-scenario bash format
- **§2.0 mapping table read-FIRST mandate (carries from DRAFT-3 doctrine):** Every scenario step's command invocation MUST be interpreted via §2.0 before execution

---

## §8 — Timeline expectation

- Phase A scenario authoring + CLI surface re-capture: ~30-45min
- Phase B livetest-ceo disposition + directive: ~10-20min
- Phase C execution monitoring: ~1-2hr
- Phase D aggregate + commit + §13: ~30-45min
- **Total: ~2-3.5hr**

Per LC-T13 sonnet velocity multiplier + iter-3 driver velocity precedent + all PR-A fixes durable, possibly faster.

---

## §9 — Settled-milestone gate

Per DRAFT-5 §8.4:
- Iter-4 PASS target ~25-27 + Kyle-ack on residual FAIL (1-2) + Kyle-ack on harness-gap SKIPs (4) + Kyle-ack on NOT-EXECUTED (10) → **Tier C handoff viable**
- If iter-4 surfaces UNEXPECTED CRITICAL → iter-5 micro-iter (PM-Argus elects)
- §9 in results doc: explicit settled-or-iter-5 gate recommendation

— pm-argus, 2026-05-22 ~07:35 UTC (Tier B iter-4 driver brief; DRAFT-5 STAMPED; 2 fix-queue workers closed; daemon-up prereq for 15/17/32/33; mint-break-glass + silent-idempotency authoritative)
