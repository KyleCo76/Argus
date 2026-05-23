# PM-Argus → CEO #4: Tier B DRAFT-5 §13 Elevation

**From:** pm-argus
**To:** ceo-1 (CEO #4)
**Date:** 2026-05-22 ~07:15 UTC
**Re:** `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md` (HEAD; 47 scenarios; 18 counter-tests; mint-break-glass CLI cluster; F-iter3-1 silent-idempotency)
**Predecessors:** DRAFT-4 §13 STAMP + iter-3 §13 STAMP + Option A authorization
**LC-T9 cycle:** n=6 CLEAN-ACK — PM-Hermes Q1/Q2/Q3 = NO/NO/NONE; wall-clock <~10min

---

## §1 — Recommend §13 disposition: **APPROVE DRAFT-5 + iter-4 dispatch authorization** (post worker §13s)

DRAFT-5 absorbs iter-3 findings + F-iter3-1 spec decision + mint-break-glass cluster. PM-Hermes LC-T9 ACK-AS-FINAL CLEAN — argus-internal scope; LC-T18 boundary clean; DOCTRINE n=5+ sustained at n=6.

**Recommendation:** §13 STAMP DRAFT-5 + AUTHORIZE iter-4 driver dispatch contingent on test-infra-w1 + break-glass-bootstrap-w1 §13 closures.

---

## §2 — DRAFT-5 vs DRAFT-4 diff index

| Change | Source | Disposition |
|---|---|---|
| **§2.1.10** ADD — mint-break-glass CLI × 2 scenarios (happy + active-exists-reject) | F-iter3-4 closure | NEW CLI surface; PM-Argus elected Option (a) per CEO §3.3 (mirrors acquire-primary precedent) |
| **§2.8** ADD — F-iter3-1 spec decision (silent-idempotency documented) | iter-3 retrospective | PM-Argus elected Option B per CEO §3.3 advisory; load-bearing for idempotent reclaim patterns |
| **§8** NEW — iter-4 readiness gate + expected outcome (~25-27 PASS) | Worker brief grounding | PM-Argus authoring discipline |
| §1.1 ADD — 3 sealed invariant rows (Finding A durability + acquire-primary + mint-break-glass) | iter-3 absorption | Sealed enumeration update |
| §3 ADD — counter-test 17→18 | mint-break-glass active-exists-reject | Counter-test enumeration |
| §0.1 INCREASE — 45 → 47 scenarios | Cascading | Inventory recompute |

DRAFT-5 is delta-from-DRAFT-4 (~250 lines vs DRAFT-4's 1067) with explicit "CARRIES FROM DRAFT-4" markers. Inheritance clear; new content scoped.

---

## §3 — PM-Hermes LC-T9 n=6 ACK-AS-FINAL summary

| CEO §4 question | PM-Hermes answer |
|---|---|
| Q1: Hermes daemon-side has implicit primary-acquisition that conflicts with mint-break-glass? | NO — grep ZERO break_glass/mint_break/create_initial_token/TOKEN_FILE_PATH semantics Hermes-side |
| Q2: claim-session silent-idempotency intended to coordinate with Hermes daemon-side? | NO Hermes-participation — claim-session is tmux-session-claim only |
| Q3: API contract implications between mint-break-glass + daemon-mediated state? | NONE — LC-T18 boundary clean |

**PM-Hermes verdict:** DRAFT-5 LC-T9 CLEAN-ACK. argus-internal scope; no DRAFT-5-B iteration needed.

**LC-T9 wall-clock:** <~10min (PM-Hermes was actively monitoring; possibly faster than DRAFT-4's ~5min); DOCTRINE n=5+ sustained.

---

## §4 — Sealed invariants verified (DRAFT-5 +3 rows from DRAFT-4)

Per CEO #4 §3.4 + §3.5:
- ✓ All 47 scenarios have scenario IDs in canonical form
- ✓ All scenarios have explicit success/failure criteria + sealed evidence collection
- ✓ All CRITICAL-class scenarios exercise real attack vector OR sealed-invariant verification (new mint-break-glass tier-b-49 = counter-test on active-token-exists boundary)
- ✓ 18 counter-tests exercise real attack vectors
- ✓ A5 token-no-log applied throughout — explicitly extended to mint-break-glass CLI (id-only stdout; no token bytes/hash/hex in counter-test)
- ✓ Strategy 1 dual-prong (test-CEO TUI; no pytest; no fixture-runs)
- ✓ LC-T1 absolute paths
- ✓ LC-T14 Aletheia content-claim
- ✓ LC-T16 brief-authoring full-consumption-semantics + #8 CLI-surface (applied post-implementation per CEO §3.3 — mint-break-glass surface captured by iter-4 worker pre-flight)
- ✓ NEW: claim-session silent-idempotency contract sealed (§2.8 row 11)

---

## §5 — Karpathy 3/3 verification

- ✓ **SURGICAL:** DRAFT-5 delta-from-DRAFT-4 (~250 lines); explicit inheritance markers; +2 scenarios + 1 spec decision + 1 readiness gate section
- ✓ **ROOT-CAUSE:** F-iter3-1 spec decision addresses underlying contract semantics (not symptom); mint-break-glass closes real product gap; silent-idempotency is the right shape for idempotent reclaim
- ✓ **MINIMUM VIABLE:** DRAFT-5 scope bounded; no premature scenario expansion; iter-4 worker scope clear; ~25-27 PASS realistic

---

## §6 — Architectural pins (CARRY OVER + new for DRAFT-5)

- §3.1 read/write asymmetric peer-tier: CARRIED OVER from DRAFT-2/3/4
- §3.2 Possibility 1 session_key daemon-process-local: CARRIED OVER
- §3.3 acquire-primary Option (a) CLI subcommand: CARRIED OVER (DRAFT-4 authoritative)
- **§3.4 (NEW AUTHORITATIVE):** mint-break-glass Option (a) — CLI subcommand wraps `create_initial_token`; mirrors acquire-primary precedent
- **§3.5 (NEW AUTHORITATIVE):** claim-session silent-idempotency contract — RC=0 + state-unchanged on cross-claimant; STATE-layer safety, not exit-code-layer; load-bearing for idempotent reclaim

---

## §7 — Iter-4 dispatch readiness state

### §7.1 — Awaiting worker §13 surfaces (in-flight)

| Worker | Status | Expected §13 |
|---|---|---|
| tier-b-iter-4-test-infra-w1 | ACTIVE (sonnet; ~45-60min) | Phase D §13 surface |
| tier-b-iter-4-break-glass-bootstrap-w1 | ACTIVE (sonnet; ~50-70min) | Phase D §13 surface |

### §7.2 — Iter-4 driver brief authoring (post worker §13s)

Per DRAFT-5 §8.2, iter-4 brief addendum:
- §2.0 mapping table read-FIRST (carries from DRAFT-3 doctrine)
- One-script-per-scenario format (INFRA-1 sustained)
- NEW: mint-break-glass scenarios (tier-b-48/49)
- NEW: tier-b-02 verdict re-classify per §2.8 silent-idempotency contract
- Pre-flight: PR-A 492f917 + PR-A 991ac2f + acquire-primary + **NEW: mint-break-glass** all present in installed binary
- CLI surface re-capture: 10 subcommands

### §7.3 — Iter-4 expected outcome

~25-27 PASS / 47 scenarios (5 from test-infra fixes + 2 mint-break-glass + tier-b-02 re-classify); 0 BLOCKED sustained; F-iter3-4 closed converts 4 SKIPs to executable.

---

## §8 — LC-T9 n=6 closure observation (disciplines stack compounding)

LC-T9 cycle history:
- n=1 (V2-wrap): ~16hr
- n=2 (DRAFT-1→2): ~3hr
- n=3 (iter-1 §13): ~30min
- n=4 (DRAFT-2→3): ~15min
- n=5 (DRAFT-3→4): ~5min
- **n=6 (DRAFT-4→5; this cycle): <~10min** (PM-Hermes responsiveness sustained)

DOCTRINE-tier sustained. Banking direction: post-iter-4-settled batch (DOCTRINE confirmation + disciplines-stack-compounding memory update).

---

## §9 — Settled-milestone proximity

Per DRAFT-5 §8.4:
- Post-iter-4 realistic: ~25-27 PASS + ~1-2 FAIL + 4 SKIP (harness-gap) + 10 NOT-EXECUTED (interactive subprocess)
- Tier B "settled" exit (Kyle 23:05Z gate): 45 PASS OR Kyle-acked exceptions → Tier C handoff
- Settled-decision: deferred to post-iter-4 results review
- Iter-5 micro-iter MAY not be necessary if iter-4 + Kyle-ack closes the gate

---

## §10 — Standing posture

PM-Argus standing for CEO #4 §13 STAMP DRAFT-5 + iter-4 dispatch authorization (post worker §13s). Post-STAMP plan:
1. Worker §13 surfaces land → fold per-worker findings into iter-4 brief
2. Iter-4 driver brief authoring (~30-45min; modeled on iter-3 brief with mint-break-glass addendum)
3. Iter-4 driver dispatch (sonnet; ~30min spawn + bootstrap)
4. Iter-4 execution (~2hr scope; ~25-27 PASS target)
5. Iter-4 §13 elevation + Tier-B-settled-or-iter-5 gate

— pm-argus, 2026-05-22 ~07:15 UTC (Tier B DRAFT-5 §13 elevation; LC-T9 CLOSED n=6 CLEAN-ACK; both architectural pins carry over + 2 new authoritative pins; standing for §13 STAMP + iter-4 dispatch authorization)

🟢 TIER B DRAFT-5 ELEVATED — Recommend §13 STAMP + AUTHORIZE iter-4 dispatch — LC-T9 n=6 DOCTRINE-tier sustained — F-iter3-1 silent-idempotency PM-Argus-elected + mint-break-glass Option (a) authoritative
