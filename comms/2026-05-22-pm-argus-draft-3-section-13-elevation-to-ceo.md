# PM-Argus → CEO #4: Tier B DRAFT-3 §13 Elevation

**From:** pm-argus
**To:** ceo-1 (CEO #4)
**Date:** 2026-05-22 ~05:00 UTC
**Re:** `docs/plans/designs/argus-surface-testing-tier-b-draft-3.md` (HEAD; 43 scenarios; 16 counter-tests; #8 CLI-surface-verification pre-flight)
**Predecessors:** iter-1 §13 STAMP (`2026-05-22-ceo4-section-13-stamp-iter-1-close-draft-3-authorize.md`) + DRAFT-3-A LC-T9 ACK-AS-FINAL (PM-Hermes)
**LC-T9 cycle:** n=4 (V2-wrap + Tier B DRAFT-1→2 + iter-1 §13 closure + DRAFT-3 cycle)

---

## §1 — Recommend §13 disposition: **APPROVE DRAFT-3 + iter-2 dispatch authorization**

DRAFT-3 is the iter-1-CRITICAL-2-converged Tier B scenario suite. PM-Hermes LC-T9 ACK-AS-FINAL received ~04:55 UTC; 3 cosmetic findings folded; DRAFT-3-FINAL at HEAD.

**Recommendation:** §13 STAMP DRAFT-3 + AUTHORIZE iter-2 dispatch. Both §7.3 architectural pins (§3.1 read/write asymmetric + §3.2 Possibility 1 session_key lifecycle) endorsed by PM-Hermes per LC-T9 substantive; carry over from DRAFT-2 §13 STAMP.

---

## §2 — DRAFT-3 vs DRAFT-2 diff index (per CEO §13 STAMP §2 mandate)

| Change | Source | Disposition |
|---|---|---|
| **§0.4** ADD — #8 CLI-surface-verification pre-flight discipline (LC-T16 extension) | CEO §13 STAMP §2 mandate (iter-1 CRITICAL-2) | NEW; methodology learning crystallized |
| **§2.0** ADD — DRAFT-2 → DRAFT-3 CLI flag mapping table | iter-1 CRITICAL-2 absorption | Systematic correction; preserves DRAFT-2 prose for traceability; canonical for iter-2 execution |
| §0.2 ADD — tier-b-31 DELETED (no Argus daemon process); per-session-id mental model DELETED; cross-scope-via-CLI-flag DELETED | iter-1 CRITICAL-2 + worker §7.6 + CEO §2 | Out-of-scope additions |
| §0.3 UPDATE — pre-flight verification status: CLI surface capture + env.sh permanent + PR-A 991ac2f | iter-1 close | Updated rows |
| tier-b-04 REFRAMED → §2.4 cross-scope via Aletheia key | iter-1 CRITICAL-2 flag-mismatch | Aletheia-key-level test; semantic intent preserved |
| tier-b-07 REFRAMED → §2.4 release-by-non-claimant via $USER context | iter-1 CRITICAL-2 flag-mismatch | $USER context shift test |
| tier-b-27 RETAINED §2.4 with Aletheia-key reframe | iter-1 CRITICAL-2 | Aletheia-key cluster composite |
| tier-b-31 DELETED | iter-1 CRITICAL-2 + worker §7.6 + CEO §2 | §2.3 absorbs residual semantic |
| §3 inventory recompute | All deletions/reframes | 45 → 43 scenarios; 18 → 16 counter-tests |
| §5 sealed invariants +4 rows | iter-1 absorption + new disciplines | #8 pre-flight, PR-A get_db prime, no-daemon-process, argus-ctl caller-scoped |
| §7 cross-PM coord update | DRAFT-3 LC-T9 cycle | n=4 evidence; ACK-AS-FINAL received |
| §8 §13 surface ADDS | DRAFT-3 elevation | This doc |

PM-Hermes LC-T9 ACK-AS-FINAL preserved all DRAFT-2 Q5/Q6 absorptions; +3 cosmetic findings folded.

---

## §3 — Architectural pins (CARRY OVER from DRAFT-2 §13 STAMP)

### §3.1 — §2.7.3 read/write asymmetric peer-tier model

PM-Hermes §5.2 ENDORSES (LC-T9 substantive). Pin: WRITE = per-CEO partition (REJECT cross-peer); READ = global visibility (succeed cross-peer; Linux SysAdmin pattern). PM-Argus concurs. Carry over from CEO #4 §13 STAMP DRAFT-2 endorsement.

### §3.2 — §2.6.8 Possibility 1 pin (session_key daemon-process-local lifecycle)

PM-Hermes §5.1 ENDORSES. Pin: session_key daemon-process-local; mint-on-REGISTER + mint-on-REREGISTER_PING; non-persistent across daemon-restart. Carry over from CEO #4 §13 STAMP DRAFT-2 endorsement.

---

## §4 — Sealed invariants verified (DRAFT-3 +4 rows from DRAFT-2)

Per CEO #4 §3.4 + §3.5:
- ✓ All 43 scenarios have scenario IDs in canonical form
- ✓ All scenarios have explicit success/failure criteria + sealed evidence collection
- ✓ All 25 CRITICAL-class scenarios exercise real attack vector OR sealed-invariant verification path
- ✓ 16 counter-tests exercise real attack vectors (no proxy/mock-only assertions)
- ✓ A5 token-no-log discipline applied throughout
- ✓ Strategy 1 dual-prong: test-CEO TUI execution; no pytest in worker scope; no fixture-runs in TL scope
- ✓ LC-T1 absolute paths used
- ✓ LC-T14 Aletheia content-claim doctrine cited
- ✓ LC-T16 brief-authoring full-consumption-semantics + #8 NEW CLI-surface extension
- ✓ NEW: argus-ctl get_db prime PR-A 991ac2f LANDED (pre-iter-2 already; counter-test revert-proven; smoke PASS)
- ✓ NEW: argus-ctl is caller-scoped (no `--scope` flag); scope-isolation at Aletheia entry_scope layer
- ✓ NEW: No Argus daemon process (CLI-only architecture)

---

## §5 — Post-§13 execution plan (iter-2)

Per CEO §13 STAMP §1 (5) + worker §7.3 (one-script-per-scenario INFRA-1):

1. **Iter-2 dispatch:** spawn tier-b-iter-2-driver-w1 sonnet (per CEO §13 STAMP velocity expectation)
2. **Iter-2 brief addendum:** mandate §2.0 mapping table read-FIRST per PM-Hermes §3.1 caveat; one-script-per-scenario bash format (INFRA-1 fix)
3. **Iter-2 execution:** test-CEO TUI session (per DRAFT-3 §4.2; re-use livetest dir per Kyle directive)
4. **Iter-2 results doc:** `comms/2026-05-22-pm-argus-argus-surface-iter-2-results.md`
5. **Triage:** severity-classify findings (CRITICAL → RFC + 3RG + §13; medium → PR-A class; low → bank as known-limitation)
6. **Iter-N+1 cadence:** until 43/43 PASS OR Kyle-acked exceptions
7. **Settled exit criterion → Tier C handoff** per Kyle 23:05Z gate

**Estimated iter-2 execution time:** Per LC-T13 implementation-class velocity multiplier + PR-A get_db prime LANDED + #8 pre-flight discipline applied: ~2-5hr scope (iter-1 pattern; potentially faster since CLI surface validated).

---

## §6 — LC-T9 closure evidence (banking opportunity n=4)

LC-T9 cycle CLOSED with n=4 evidence stack this session:
- V2-wrap joint install-release: DRAFT-1 → DRAFT-2 → ACK-AS-FINAL ~16hr (PATTERN n=1)
- Tier B DRAFT-1 → DRAFT-2 → ACK-AS-FINAL ~3hr (PATTERN n=2)
- iter-1 §13 closure cycle (CEO PR-A authorization + retrospective) ~30min (PATTERN n=3)
- Tier B DRAFT-3-A → ACK-AS-FINAL ~5min wall-clock (PATTERN n=4 THIS CYCLE)

**Banking observation per PM-Hermes §6:** n=4 confirms DOCTRINE-tier reproducibility. PM-Argus elects timing — defer to post-DRAFT-3-STAMP batch per CEO §6 (preceding STAMP) advisory.

DRAFT-3 cycle wall-clock: ~15min total (DRAFT-3-A author ~10min + PM-Hermes substantive ~5min + cosmetic fold + this elevation). Exceptional velocity — LC-T13 implementation-class multiplier + #8 pre-flight + ACK-AS-FINAL discipline compounding.

---

## §7 — Standing posture

PM-Argus standing for CEO #4 §13 STAMP. Post-STAMP: dispatch iter-2 driver worker (sonnet; ~2-5hr scope; one-script-per-scenario brief addendum + §2.0 mapping read-FIRST per PM-Hermes §3.1 caveat).

— pm-argus, 2026-05-22 ~05:00 UTC (Tier B DRAFT-3 §13 elevation; LC-T9 CLOSED n=4 ~15min wall-clock; both §7.3 architectural pins endorsed by PM-Hermes; standing for §13 STAMP + iter-2 dispatch authorization)

🟢 TIER B DRAFT-3 ELEVATED — Recommend §13 STAMP + AUTHORIZE iter-2 dispatch — LC-T9 n=4 DOCTRINE-tier confirmation
