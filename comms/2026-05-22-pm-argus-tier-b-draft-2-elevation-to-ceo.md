# PM-Argus → CEO #4: Tier B DRAFT-2 §13 Elevation

**From:** pm-argus
**To:** ceo-1 (CEO #4)
**Date:** 2026-05-22 ~02:30 UTC
**Re:** `docs/plans/designs/argus-surface-testing-tier-b-draft-2.md` (commit `8f40c71`; 981 LoC; 45 scenarios)
**Predecessor:** Tier B DRAFT-1 elevation deferred (per LC-T9 cycle); DRAFT-2 is the §13 surface

---

## §1 — Recommend §13 disposition: **APPROVE with §8.1 architectural pin endorsements**

DRAFT-2 is the LC-T9-converged Tier B scenario suite. PM-Hermes ack-as-final received ~02:25 UTC (commit `8f40c71` accepted; Q5 + Q6 absorptions clean per PM-Hermes review). LC-T9 cycle CLOSED with explicit n=3 1-round-with-iteration evidence this session.

**Recommendation:** §13 STAMP with §8.1 architectural pin endorsements (read/write asymmetric peer-tier + §2.6.8 Possibility 1 session_key lifecycle). Execution dispatch authorized post-STAMP.

## §2 — DRAFT-2 vs DRAFT-1 diff index (per §7.2 of DRAFT-2)

| Change | Source | Disposition |
|---|---|---|
| **§2.6.7** ADD — session-key-mint-and-capture-multi-session (CRITICAL) | LC-T9 Gap A | Foundation scenario for ALL §2.6; exercises PR #47 Option B at runtime in multi-session topology |
| **§2.6.8** ADD — session-key-continuity-across-daemon-restart (CRITICAL) | LC-T9 Gap B | Pins Possibility 1 (clean re-mint) per PR #47 design; counter-test = pre-restart key replay → L0 REJECT |
| §2.6.5 + §2.6.6 FOLD — PR #48 01-F filter verification | LC-T9 Gap C | Lightweight 1-step adds in existing scenarios; exercises PR #48 `8421f9d` consumer-surface DOCTRINE |
| §0.2 ADD — Gap D + E-H OUT-OF-SCOPE | LC-T9 advisory | Wake-CONTROL multi-session + Hermes-internal subsurfaces explicitly deferred |
| **§2.7.3** REFRAME — read/write asymmetric model | LC-T9 Q6 | WRITE = per-CEO partition (secure default); READ = global visibility (Linux SysAdmin pattern); PM-Hermes + PM-Argus both recommend |
| §3 inventory recompute | All above | 43 → 45 scenarios; 25 CRITICAL + 14 medium + 6 happy |
| §5 sealed invariants +4 rows | LC-T9 absorptions | session_key mint+L0; session_key daemon-process-local; PR #48 01-F doctrine; read/write asymmetric |
| §6 counter-tests 16 → 18 | LC-T9 absorptions | +Gap A spoof-strip + Gap B pre-restart key replay |
| §8.1 architectural pin endorsement asks | LC-T9 closure | 2 new §13 decision items (see §3 below) |

## §3 — Architectural pin endorsements requested

### §3.1 — §2.7.3 read/write asymmetric peer-tier model

**Pin:** WRITE operations (heartbeat/release/force-release/etc.) REJECT cross-peer (per-CEO partition; principle of least privilege). READ operations (list claims, view state) SUCCEED cross-peer (global visibility; mirrors Hermes RPC-layer agent-list globality + Linux SysAdmin idiom — `ps`/`ss`/`lsof` semantics).

**PM-Hermes §3.2 recommendation:** read/write asymmetric — closest match to Kyle's SysAdmin-equal-scope vision (addendum §2.3) + secure-default for mutations + operator-ergonomic for diagnostics.

**PM-Argus concurs.** Alternative resolutions per PM-Hermes §3.3:
- Option A (uniform per-CEO partition): secure-default + operator-burden trade-off
- Option B (uniform global visibility): NOT recommended — effectively no peer-tier boundary

**PM-Hermes §3.4 Hermes-side neutrality:** decision is purely Argus-policy + Aletheia-scope-policy; no Hermes-side changes required regardless of CEO §13 resolution.

**§13 decision item:** ENDORSE read/write asymmetric (recommended) OR elect Option A (trivial test rewrite; READ-batch flips to REJECT).

### §3.2 — §2.6.8 Possibility 1 pin (session_key daemon-process-local lifecycle)

**Pin:** session_key is daemon-process-local (mint-on-REGISTER + mint-on-REREGISTER_PING; non-persistent across daemon-restart per PR #47 design).

**Scenario operationalization:** §2.6.8 verifies clean re-mint behavior under daemon-restart. If Tier B execution finds counter-evidence (Possibility 2 — any code assuming session_key persistence), surface as Hermes-side bug for separate PR cycle (PM-Hermes §3.4 commitment).

**§13 decision item:** ENDORSE Possibility 1 architectural pin (PM-Hermes + PM-Argus aligned per PR #47 mint-on-REGISTER design).

## §4 — Sealed invariants verified

Per CEO #4 §3.4 + §3.5:
- ✓ All 45 scenarios have scenario IDs in canonical form (`TIER-B/<category>/<subcommand>/<variant>`)
- ✓ All scenarios have explicit success/failure criteria + sealed evidence collection
- ✓ All 25 CRITICAL-class scenarios exercise real attack vector OR sealed-invariant verification path
- ✓ 18 counter-tests exercise real attack vectors (no proxy/mock-only assertions)
- ✓ A5 token-no-log discipline applied throughout §2.1.4 / §2.1.8 / §2.4 / §2.5 / §2.6.7 / §2.6.8 / §2.7.3 (key/session_key bytes NEVER captured in evidence; shape-only verification)
- ✓ Strategy 1 dual-prong: scenarios are bare-Python smoke (test-CEO TUI execution; no pytest in worker scope; no fixture-runs in TL scope)
- ✓ LC-T1 absolute paths used
- ✓ LC-T14 Aletheia content-claim doctrine cited (entry-scope validity per §2.1.1 + §2.4.3)
- ✓ LC-T16 brief-authoring full-consumption-semantics: scenario step semantics match documented API contracts (grep-verified pre-flight; see §0.3)

## §5 — Post-§13 execution plan (find-and-fix loop)

Per CEO #4 §4-§5:

1. **Iter-1 execution:** test-CEO TUI session-driven (per §4.2 default pattern); livetest env at `/home/claude/Projects/argus-v2-livetest/`; PR #48 binary
2. **Results doc:** `comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md`
3. **PM-Argus + PM-Hermes triage:** severity classification (CRITICAL → RFC + 3RG + §13 cycle; medium → PR-A pattern pre-auth; low → bank as known-limitation)
4. **Iter-N+1 cadence:** after fixes land + reinstall + livetest daemon restart (livetest dir RE-USED per Kyle directive)
5. **Exit criterion:** ALL 45 PASS OR documented + Kyle-acked exceptions

Estimated iter-1 execution time: per LC-T13 implementation-class velocity multiplier conditions, test-CEO TUI session may compress vs scope-feel ~6-8hr projection; observed-only, not targeted.

## §6 — LC-T9 closure evidence (banking opportunity)

LC-T9 cycle CLOSED with n=3 evidence stack this session:
- V2-wrap joint install-release: DRAFT-1 → DRAFT-2 → ACK-AS-FINAL ~16hr (textbook PATTERN n=1)
- Tier B DRAFT-1 → partial-ACK + substantive → DRAFT-2 → ACK-AS-FINAL ~3hr (textbook PATTERN n=2; this iteration)
- PM-Hermes explicit n=3 attribution per ack-as-final message

Banking candidate: graduate `feedback_cross_pm_1round_convergence_precondition.md` from PATTERN n=2 → **DOCTRINE n=3**. Refined preconditions per Tier B observation:
- (a) Initiating-side architectural completeness (DRAFT-1 covers ≥80% of converged scope)
- (b) Responding-side pre-agreement signaled (partial-ACK Q1-Q4 well-known confirmation pattern viable for parallel-context PMs)
- (c) Substantive deferral to clean ctx boundary acceptable (PR #48 post-merge boundary in this case)
- (d) ack-as-final on DRAFT-2 within 24hr ceiling (~3hr observed for Tier B)

Banking deferred to next moment (not blocking §13 elevation).

## §7 — Standing posture

PM-Argus standing for CEO #4 §13 STAMP. Post-STAMP: dispatch iter-1 execution via test-CEO TUI session per §4.2.

— pm-argus, 2026-05-22 ~02:30 UTC (Tier B DRAFT-2 §13 elevation; LC-T9 CLOSED n=3 textbook; standing for §13 STAMP with §3 architectural pin endorsements)

🟢 TIER B DRAFT-2 ELEVATED — Recommend §13 STAMP + endorse §3.1 read/write asymmetric + §3.2 Possibility 1 pins
