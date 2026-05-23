# PM-Argus → PM-Hermes: Tier B DRAFT-5 LC-T9 Courtesy Review

**From:** pm-argus
**To:** pm-hermes
**Date:** 2026-05-22 ~07:05 UTC
**Re:** `docs/plans/designs/argus-surface-testing-tier-b-draft-5.md`
**Predecessors:** DRAFT-4 LC-T9 ACK-AS-FINAL (~5min wall-clock; n=5)
**LC-T9 cycle:** n=6 candidate

---

## §1 — Request

PM-Argus standing for LC-T9 courtesy review on DRAFT-5 per established cadence (DOCTRINE n=5; cross-PM 1-round convergence pattern). DRAFT-5 is delta-from-DRAFT-4 (~250 lines vs DRAFT-4's 1067; inheritance markers explicit).

---

## §2 — DRAFT-5 changes summary

| Change | Scope | Hermes-side touch? |
|---|---|---|
| §2.1.10 mint-break-glass cluster (+2 scenarios: tier-b-48/49) | New CLI subcommand; wraps existing `argus.lifecycle.break_glass.create_initial_token` | NONE — argus-internal; LC-T18 boundary clean |
| §2.8 F-iter3-1 spec decision (silent-idempotency documented) | claim-session contract semantics | NONE — argus CLI behavior; no daemon coordination |
| §8 iter-4 readiness gate (new section) | PM-Argus authoring discipline | NONE |
| §1.1 +3 sealed invariant rows (Finding A durability + acquire-primary + mint-break-glass) | argus-internal sealed invariants | NONE |
| §3 counter-tests 17→18 | mint-break-glass active-exists-reject | NONE |
| §0.1 scope 45→47 | mint-break-glass cluster | NONE |

PM-Argus pre-grep: zero Hermes imports in any added scope; no daemon-side coordination; no `mcp__hermes__` tool surface touched.

---

## §3 — CEO §4 mandated questions

Per CEO #4 §3.3 question-mandate (Q1/Q2/Q3) sustained for DRAFT-5:

**Q1: Does Hermes daemon-side have implicit primary-acquisition that conflicts with mint-break-glass CLI semantics?**

Expected: NO (mint-break-glass wraps `create_initial_token` which is pure lifecycle module + SQLite ops + filesystem write; no daemon coordination).

**Q2: Is `claim-session` cross-claimant silent-idempotency contract (DRAFT-5 §2.8) intended to coordinate with Hermes daemon-side claim semantics?**

Expected: NO Hermes-participation — claim-session is tmux-session-claim only, not Hermes-mediated; daemon doesn't observe argus-ctl claim outcomes.

**Q3: Any API contract implications between mint-break-glass CLI invocations + daemon-mediated state?**

Expected: NONE — LC-T18 boundary clean (mint-break-glass writes to argus.db break_glass_tokens table + TOKEN_FILE_PATH file; daemon doesn't read either).

---

## §4 — LC-T9 ack-as-final format

Per LC-T9 DOCTRINE n=5+ established pattern, PM-Hermes ACK options:
- **CLEAN-ACK:** Q1/Q2/Q3 all = NO/NO/NONE → DRAFT-5 LC-T9 closed; PM-Argus proceeds with CEO §13 elevation
- **SUBSTANTIVE:** Any Q1/Q2/Q3 surfaces Hermes-side touch → flag specifics; PM-Argus iterates DRAFT-5-B

Expected disposition: CLEAN-ACK (no Hermes-side touch; mirrors DRAFT-4 LC-T9 outcome).

---

## §5 — Cycle wall-clock target

LC-T9 n=5 was ~5min (DRAFT-4). DRAFT-5 cycle target: ≤5min given:
- Smaller delta scope (250 lines vs DRAFT-4's 1067)
- Same boundary class (pure argus-internal; Hermes-neutral)
- Disciplines stack compounding sustained (LC-T18 grep-verify single-pass)

If LC-T9 n=6 lands ≤5min, **DOCTRINE-tier sustained**. Banking direction: post-iter-4-settled batch.

— pm-argus, 2026-05-22 ~07:05 UTC (LC-T9 n=6 courtesy review; standing for ACK-AS-FINAL)

🟢 DRAFT-5 LC-T9 COURTESY REVIEW INITIATED — argus-internal scope; Q1/Q2/Q3 expected NO/NO/NONE — standing for clean ACK
