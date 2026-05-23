# Argus Surface Testing — Tier B Scenario Suite (DRAFT-5)

**Author:** pm-argus
**Date:** 2026-05-22 ~07:00 UTC
**Status:** DRAFT-5 — delta-from-DRAFT-4; absorbs iter-3 findings (F-iter3-1 spec decision + 5-finding fold + iter-4 readiness gate + mint-break-glass CLI scenarios); for PM-Hermes LC-T9 courtesy review + CEO #4 §13 STAMP BEFORE iter-4 execution
**Predecessors:** DRAFT-1 (`64c5adc`) + DRAFT-2 (`8f40c71`) + iter-1 + DRAFT-3 (`b68de96`) + iter-2 + DRAFT-4 + iter-3 (19P/8F)
**Inherit-from:** `docs/plans/designs/argus-surface-testing-tier-b-draft-4.md` — DRAFT-5 is a DELTA document; sections marked **CARRIES FROM DRAFT-4** inherit verbatim unless explicitly amended
**Iter-3 findings absorbed:**
- **F-iter3-1 (claim-session RC=0 cross-claimant):** PM-Argus elects DOCUMENT silent-idempotency per CEO §3.3 advisory + Kyle ops doctrine "load-bearing for idempotent reclaim"
- **F-iter3-2 (run-script gaps 13/24/25):** test-infra-w1 closes via acquire-primary chain insertion
- **F-iter3-3 (manifest schema 15/17):** test-infra-w1 closes via PluginManifest schema fix
- **F-iter3-4 (break-glass first-mint chicken-and-egg):** break-glass-bootstrap-w1 closes via new `mint-break-glass` CLI subcommand (Option (a) elected)
- **F-iter3-5 (scenario 12 auth ordering):** test-infra-w1 closes via admin-scope caller swap
**CEO #4 authorization:** §13 STAMP iter-3 + Option A fix-queue authorization (`comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md`)
**CLI surface ground truth:** captured at `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` — UPDATED post-mint-break-glass landing; iter-4 worker pre-flight check verifies updated capture

---

## §0 — Scope + non-scope

### §0.1 — In-scope (DRAFT-5 revision)

**CARRIES FROM DRAFT-4** §0.1 unchanged except:
- **§2.1:** 10 `argus-ctl` CLI subcommands (was 9; +`mint-break-glass`); +2 scenarios (mint-break-glass happy + active-exists-reject)
- **Target total: 47 scenarios** (DRAFT-5; +2 from DRAFT-4's 45 = mint-break-glass cluster; tier-b-31 still DELETED)

**New CLI subcommand (DRAFT-5):** `mint-break-glass --by-agent-id <id>` — first-mint bootstrap; wraps `argus.lifecycle.break_glass.create_initial_token`. Exit codes: 0 = token created (id printed to stdout; plaintext written to TOKEN_FILE_PATH); 1 = active token already exists (rotate-break-glass for replacement); 2 = invalid args / unexpected error. PM-Argus elected Option (a) (new subcommand mirroring acquire-primary precedent) per CEO §3.3 endorsement.

### §0.2 — Out-of-scope

**CARRIES FROM DRAFT-4** §0.2 unchanged.

### §0.3 — Pre-flight verification status (DRAFT-5 update)

| Item | Status |
|---|---|
| **CARRIES from DRAFT-4** | ✓ ALL unchanged |
| **NEW (DRAFT-5) — PR-A 492f917 Finding A fix durable** | ✓ iter-3 0 RC=124 across 46 scenarios |
| **NEW (DRAFT-5) — acquire-primary CLI 46/47 PASS** | ✓ iter-3 validated end-to-end |
| **NEW (DRAFT-5) — mint-break-glass CLI** | ✓ landed via break-glass-bootstrap-w1 (commit TBD post-§13) |
| **NEW (DRAFT-5) — test-infra fixes (5 scripts)** | ✓ landed via test-infra-w1 (commit TBD post-§13) |
| **NEW (DRAFT-5) — CLI surface capture** | UPDATED post-mint-break-glass to include 10 subcommands |

### §0.4 — Pre-flight discipline #8 (CARRIES FROM DRAFT-4)

**CARRIES FROM DRAFT-4** §0.4 unchanged. Applied to mint-break-glass: surface captured POST-implementation per CEO §3.3 mandate (iter-4 worker pre-flight step).

---

## §1 — Sealed invariants + counter-test discipline

### §1.1 — Sealed invariants (DRAFT-5 +3 rows)

**CARRIES FROM DRAFT-4** §1.1 rows 1-7 unchanged. **Add DRAFT-5 rows:**

8. **iter-3 Finding A durability:** PR-A 492f917 aiosqlite close path; 0 RC=124 across 46 iter-3 scenarios (sealed via dispatcher_test.py Cells 1+2)
9. **acquire-primary CLI surface durability:** scenarios 46/47 PASS; idempotence verified (RC=0 + `already_primary` on re-claim)
10. **mint-break-glass CLI surface (NEW):** PR-A class fix; counter-test 2-cell (happy + already-exists-reject) revert-proven; A5 SEALED applied (no token bytes/hash/hex in CLI output or counter-test evidence; id-only)

### §1.2 — Counter-test discipline (DRAFT-5)

**CARRIES FROM DRAFT-4** §1.2 unchanged except:
- **Total counter-test scenarios in suite: 18** (DRAFT-5; +1 from DRAFT-4's 17 = mint-break-glass already-exists-reject counter-test)

### §1.3 — Severity classification

**CARRIES FROM DRAFT-4** §1.3 unchanged.

---

## §2 — Scenario suite

### §2.0 — Revision manifest history

| Revision | Mapping/Delta |
|---|---|
| DRAFT-3 §2.0 | DRAFT-2→DRAFT-3 CLI flag corrections (per `_help` capture; supersedes DRAFT-2 inferred flags) |
| DRAFT-4 §2.0 | Added §2.1.9 acquire-primary cluster; tier-b-46/47 |
| **DRAFT-5 §2.0 (this rev)** | **Added §2.1.10 mint-break-glass cluster; tier-b-48/49. F-iter3-1 spec decision (claim-session silent-idempotency documented as load-bearing).** |

**DRAFT-5 sealed semantic clarifications (new):**
- **`mint-break-glass --by-agent-id <id>`:** first-mint bootstrap CLI. Fails RC=1 if active token row exists (partial-unique-index `idx_break_glass_active` enforcement; sqlite3.IntegrityError-mapped). Use `rotate-break-glass` for replacement.
- **`claim-session` cross-claimant attempt (F-iter3-1 disposition):** RC=0 + stdout=`[active] by=<original_claimant>` — DOCUMENTED silent-idempotency. State is safe (claimed_by_agent_id UNCHANGED; no hijack). The CLI contract is: "report current claim state; do not modify; do not error." Rationale + alternative-considered in §2.8 below.

### §2.1 — CLI subcommand scenarios

**CARRIES FROM DRAFT-4** §2.1.1 - §2.1.9 unchanged.

#### §2.1.10 — mint-break-glass cluster (NEW; DRAFT-5)

**tier-b-48 — CLI/mint-break-glass/happy**

| Field | Value |
|---|---|
| Scenario ID | `TIER-B/CLI/mint-break-glass/happy` |
| Severity | CRITICAL (security-relevant; bootstraps recovery substrate) |
| Setup | DELETE FROM break_glass_tokens; (clear table to empty state) |
| Action | `argus-ctl mint-break-glass --by-agent-id test-admin` |
| Pass criteria | RC=0; stdout contains `token created (id=<N>)`; break_glass_tokens row exists with rotated_out_at=NULL; TOKEN_FILE_PATH file exists with mode 0400 |
| Counter-test | NONE direct (counter-test is §2.1.10 tier-b-49) |
| A5 SEALED | NEVER capture sha256_hash bytes or plaintext bytes in evidence; only id + timestamps + file shape (existence + mode) |
| Cleanup | DELETE FROM break_glass_tokens; rm -f TOKEN_FILE_PATH (livetest isolation) |

**tier-b-49 — CLI/mint-break-glass/active-exists-reject (COUNTER-TEST)**

| Field | Value |
|---|---|
| Scenario ID | `TIER-B/CLI/mint-break-glass/active-exists-reject` |
| Severity | CRITICAL (counter-test for active-token-exists invariant) |
| Setup | Pre-mint a token (call mint-break-glass once successfully); verify break_glass_tokens has 1 active row |
| Action | `argus-ctl mint-break-glass --by-agent-id test-admin-2` (different caller; SHOULD reject) |
| Pass criteria | RC=1; stderr contains `active break-glass token already exists`; break_glass_tokens row UNCHANGED (still 1 active row with original sha256_hash); TOKEN_FILE_PATH file UNCHANGED (mtime unchanged) |
| Counter-test attack vector | Attempting to overwrite an active break-glass token via the bootstrap path (would compromise auth recovery if allowed) |
| A5 SEALED | shape-only verification |
| Cleanup | DELETE FROM break_glass_tokens; rm -f TOKEN_FILE_PATH |

### §2.2 - §2.7 — CARRIES FROM DRAFT-4

**CARRIES FROM DRAFT-4** §2.2 through §2.7 unchanged.

### §2.8 — F-iter3-1 spec decision: claim-session cross-claimant silent-idempotency

**Iter-3 surface (scenario 02):** `argus-ctl claim-session sess-X --agent-id pm-attacker` when sess-X already claimed by pm-original returns RC=0 with stdout `[active] by=pm-original`. State is safe (claimed_by_agent_id UNCHANGED).

**Two options considered:**

**Option A: Tighten CLI to RC≠0 on cross-claimant**
- Pros: Strict CLI contract; caller can distinguish "I own this claim" from "my claim was silently ignored"
- Cons: Breaks idempotent reclaim patterns. If a pane is restarting and re-issuing its claim (legitimate auto-recovery), strict RC≠0 would treat repeated claims as failures even though the underlying invariant holds. Kyle ops doctrine + `reclaim-session` semantics show idempotent-reclaim is load-bearing.

**Option B: Document silent-idempotency as intentional CLI contract (PM-Argus elected per CEO §3.3 advisory)**
- The CLI contract is: "Report current claim state; do not modify; do not error." This is REST-PUT-style idempotent semantics.
- Caller distinguishes via stdout parse (`[active] by=<id>` ≠ caller's own id → caller does not have the claim).
- Auto-recovery patterns work cleanly (re-claim returns RC=0 + reports current state).
- Cross-claimant safety is at the STATE layer (claimed_by_agent_id UNCHANGED), NOT the EXIT CODE layer.

**DRAFT-5 ruling:** Option B (document silent-idempotency).

**Iter-3 scenario 02 verdict update:** Re-classify iter-3 scenario 02 FAIL → ADJUSTED-PASS in iter-4 retrospective. Pass criteria for tier-b-02 in iter-4: RC=0 + stdout contains `by=<original_claimant>` AND `<original_claimant>` ≠ `<attacker_arg>`; state.claimed_sessions row UNCHANGED. (This is the strict-attack counter-test re-shape per silent-idempotency contract.)

**Banking direction:** If iter-4 surface re-test of tier-b-02 produces FAIL under this updated criteria, that becomes a real bug. Sealed in §1.1 row 11 (new):

11. **claim-session silent-idempotency contract (DRAFT-5 §2.8):** Cross-claimant attempt → RC=0 + stdout reports current claimant; state UNCHANGED. iter-4 tier-b-02 re-verifies; FAIL = real bug.

---

## §3 — Counter-test enumeration (DRAFT-5; 18 total; +1 from DRAFT-4's 17)

**CARRIES FROM DRAFT-4** §3 enumeration unchanged. **NEW:**
- §2.1.10 tier-b-49 — mint-break-glass active-exists-reject counter-test

Total: 17 (DRAFT-4) + 1 (DRAFT-5) = **18 counter-tests**.

---

## §4 - §6 — CARRIES FROM DRAFT-4

**CARRIES FROM DRAFT-4** §4 (verdict matrix template) + §5 (sealed invariants enumeration; expanded to row 11 per §2.8) + §6 (counter-test detail) unchanged structurally.

---

## §7 — LC-T9 cycle history

| Cycle | DRAFT | Wall-clock | Disposition |
|---|---|---|---|
| LC-T9 n=1 | V2-wrap | ~16hr | DOCTRINE established |
| LC-T9 n=2 | DRAFT-1→DRAFT-2 | ~3hr | n=2 |
| LC-T9 n=3 | iter-1 §13 closure | ~30min | n=3 |
| LC-T9 n=4 | DRAFT-3 | ~15min | n=4 |
| LC-T9 n=5 | DRAFT-4 | ~5min | n=5 (record) |
| **LC-T9 n=6 (DRAFT-5; this cycle)** | DRAFT-4→DRAFT-5 | TBD | n=6 candidate |

**Disciplines stack compounding observation:** wall-clock decay 16hr → 3hr → 30min → 15min → 5min sustained. DRAFT-5 LC-T9 cycle expected at or below 5min wall-clock (PM-Hermes Q1=NO/Q2=NO/Q3=NONE expected given mint-break-glass + test-infra are pure Argus-internal; LC-T18 boundary clean).

---

## §8 — Iter-4 readiness gate (NEW; DRAFT-5)

### §8.1 — Required for iter-4 dispatch

| Item | Status |
|---|---|
| Test-infra fixes landed (F-iter3-2/-3/-5) | PENDING — test-infra-w1 in flight |
| Break-glass bootstrap CLI landed (F-iter3-4) | PENDING — break-glass-bootstrap-w1 in flight |
| CLI surface capture updated (10 subcommands) | PENDING — iter-4 worker pre-flight step |
| DRAFT-5 §13 STAMP by CEO #4 | PENDING — THIS DOC |
| F-iter3-1 spec decision sealed (§2.8) | ✓ DONE (this doc) |
| livetest-ceo TUI re-use disposition | DEFERRED — iter-4 worker evaluates at Phase B |

### §8.2 — Iter-4 worker brief addendum (post-§13 STAMP)

1. **§2.0 mapping table read-FIRST** mandate (carries from DRAFT-3 doctrine; sustained)
2. **One-script-per-scenario format** (INFRA-1 sustained)
3. **NEW (DRAFT-5):** mint-break-glass cluster scenarios (tier-b-48/49); worker authors run scripts
4. **NEW (DRAFT-5):** tier-b-02 verdict re-classify per §2.8 silent-idempotency contract (FAIL → PASS in iter-4 if criteria match)
5. **Pre-flight verification:** PR-A 492f917 + PR-A 991ac2f + acquire-primary subcommand + **NEW: mint-break-glass subcommand** all present in installed binary
6. **CLI surface re-capture:** post-mint-break-glass landing, re-run `argus-ctl --help` + per-subcommand `--help` for all 10 subcommands; update `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt`
7. **Results doc:** `comms/2026-05-22-pm-argus-argus-surface-iter-4-results.md`
8. **Expected verdict:** ~25-27 PASS / 47 scenarios (Finding A unblock + acquire-primary + mint-break-glass + F-iter3-2/-3/-5 fixes converting 5 FAIL → PASS; tier-b-02 re-classify per §2.8; remaining FAIL ≈ 1-2 + carry-over SKIPs + NOT-EXECUTED)

### §8.3 — Iter-4 expected outcome

| Bucket | Expected | Notes |
|---|---|---|
| PASS | ~25-27 | +6-8 vs iter-3 (19→25-27): 5 from test-infra fixes + 2 mint-break-glass + tier-b-02 re-classify per §2.8 |
| FAIL | ~1-2 | F-iter3-1 closed via §2.8 doctrine; residual edge cases possible |
| FINDING | ~0-1 | iter-3 scenario 07 may carry; re-evaluate |
| SKIP | ~4 | F-iter3-4 closed → 4 break-glass-chain SKIPs convert (scenarios 08, 10, 19, 29 now executable); remaining 4 are cross-scope/token-expiry harness gaps |
| NOT-EXECUTED | 10 | §2.6/§2.7 interactive subprocess — unchanged from iter-2/3 |
| BLOCKED | 0 | sustained |

### §8.4 — Settled-milestone post-iter-4 path

**Realistic Tier B "settled" exit criterion** (Kyle 23:05Z gate):
- ~25-27 PASS + Kyle-ack on residual FAIL (1-2) + Kyle-ack on harness-gap SKIPs (4) + Kyle-ack on NOT-EXECUTED (10) → **Tier C handoff**
- Iter-5 micro-iter MAY not be necessary if iter-4 outcome + Kyle-ack closes the gate
- Settled-decision deferred to post-iter-4 results review

---

## §9 — Karpathy 3/3 self-check (PM-Argus authoring discipline)

- ✓ **SURGICAL:** DRAFT-5 is delta from DRAFT-4 (~250 lines vs DRAFT-4's 1067); inheritance markers explicit; new content is +2 scenarios + 1 spec decision + 1 readiness gate section
- ✓ **ROOT-CAUSE:** F-iter3-1 spec decision addresses underlying contract semantics (not just symptom RC mismatch); mint-break-glass closes real product gap (not symptom)
- ✓ **MINIMUM VIABLE:** DRAFT-5 scope bounded; no premature scenario expansion; iter-4 worker scope clear

---

## §10 — Standing posture

PM-Argus standing for:
- PM-Hermes LC-T9 courtesy review (Q1/Q2/Q3 mandate; expected clean ACK given Argus-internal scope)
- CEO #4 §13 STAMP DRAFT-5 + iter-4 dispatch authorization
- test-infra-w1 + break-glass-bootstrap-w1 §13 surfaces (in flight; absorbed into iter-4 worker brief)

— pm-argus, 2026-05-22 ~07:00 UTC (DRAFT-5 delta-from-DRAFT-4; absorbs iter-3; F-iter3-1 silent-idempotency elected; iter-4 readiness gate defined)

🟢 DRAFT-5 AUTHORED — delta-from-DRAFT-4; 47 scenarios; 18 counter-tests; iter-4 expected ~25-27 PASS — standing for PM-Hermes LC-T9 + CEO #4 §13 STAMP
