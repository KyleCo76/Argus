# Tier C Iter-1 Fix-Queue Results

**Worker:** tier-c-iter-1-fix-queue-w1
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-1 + Path A iter-2 authorize
**Commit (argus):** 57cab0b — fix(tier-c/iter-1): fix-queue P1+P3-argus — LC-T21 auth gate + cli.py exit code
**Commit (livetest):** 7c85191 — fix(tier-c/iter-1): fix-queue P2+P3+P4 — LC-T22 manifest order + schema fixes + probe setup

---

## §1 — Per-Priority Verdict

| Priority | Fix | Verdict | Evidence |
|---|---|---|---|
| P1 | LC-T21 zero-key auth gate | **PASS** | tier-c-51: broken_key_claim_rc=4 (EXIT_AUTH_DENIED) |
| P2 | LC-T22 chaos-ordering MANIFEST.txt | **PASS** | 06/31/32/33/36/37 at positions 49-54 (END) |
| P3 | F-iter4-1 break-glass token encoding | **PASS** | tier-c-14: rotate_rc=0, token_rotated=YES, old_rc=1 |
| P4 | cross-pm-api-probe.py setup fix | **PASS** | tier-c-41: PASS (cross_rc=4), setup exits 0 |

---

## §2 — Commit References

**Argus repo** (`/home/claude/Projects/kyle-projects/argus/`):
- SHA: `57cab0b`
- Scope: argus/ctl/_auth.py (NEW), argus/claim/cli.py, 4 subcommand wires, REVERT-PROVE.md

**Livetest repo** (`/home/claude/Projects/argus-v2-livetest/`):
- SHA: `7c85191`
- Scope: MANIFEST.txt, tier-c-14.sh (SQL schema), tier-c-28.sh (SQL schema), cross-pm-api-probe.py

---

## §3 — Revert-Prove Evidence Summary

Security gate (P1/LC-T21) revert-prove cycle:
- Fix ACTIVE → tier-c-51 VERDICT=PASS (broken_key_claim_rc=4)
- Fix STUBBED → tier-c-51 VERDICT=FINDING (broken_key_claim_rc=0, all-zeros key accepted)
- Fix RESTORED → tier-c-51 VERDICT=PASS (broken_key_claim_rc=4)

Full evidence: `tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md`

**Security invariant confirmed:** auth gate REQUIRED for LC-T21 compliance; without it, zero-key bypass is trivially reproducible.

---

## §4 — Forward Smoke-PASS Verification

| Scenario | Fix | Verdict |
|---|---|---|
| tier-c-51 | P1 LC-T21 | PASS (broken_key_claim_rc=4) |
| tier-c-14 | P3 hex encoding + SQL schema | PASS (rotate_rc=0, token_rotated=YES, old_rc=1) |
| tier-c-41 | P4 probe setup | PASS (cross_rc=4) |
| MANIFEST.txt order | P2 LC-T22 | VERIFIED (daemon-chaos at positions 49-54) |

---

## §5 — Banking Observation Candidates

### LC-T23 candidate: test script SQL schema drift
tier-c-14 and tier-c-28 both had `status='active'` and `minted_at` column references where the actual schema uses `rotated_out_at IS NULL` and `created_at`. Pre-flight verification of SQL column names against actual schema is a distinct gap from ruff/pyright checks (which only cover Python). Pattern: test scripts should validate column names against `.schema` before accepting. n=2 same-session.

### LC-T24 candidate: probe setup idempotency
`cross-pm-api-probe.py` created 0400 keyfiles but didn't handle re-entrant setup (file already exists). Pattern: any tool that writes key material files must handle idempotent re-entry (chmod+unlink before write). n=1.

---

## §6 — §13 Ask to PM-Argus

Fix-queue COMPLETE. All 4 priorities PASS. Security gate P1 (LC-T21) revert-prove confirmed. Iter-2 driver dispatch ready.

**Iter-2 inherits:**
- Re-ordered MANIFEST.txt (P2): cascade FAIL pattern eliminated
- LIVETEST_ALETHEIA_KEY auth gate (P1): iter-2 will use a valid key
- cross-pm-probe setup operational (P4): §2.9.1-2.9.4 now EXECUTABLE
- F-iter4-1 carryover landed (P3): break-glass scenarios PASS

**§13 surface request to PM-Argus:**
tier-c-iter-1-fix-queue COMPLETE. P1/P2/P3/P4 PASS. Commits: argus 57cab0b + livetest 7c85191. Revert-prove confirmed P1 security gate active. Iter-2 driver dispatch ready.
