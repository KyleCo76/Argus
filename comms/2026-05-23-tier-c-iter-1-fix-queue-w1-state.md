# tier-c-iter-1-fix-queue-w1 — CTX State Doc

**Worker:** tier-c-iter-1-fix-queue-w1
**Date:** 2026-05-23
**Context:** 62% (ctx-warn boundary)
**Status:** ALL FIXES COMPLETE — commit + §13 remaining

---

## Fix Status (All 4 DONE)

### P1 LC-T21 zero-key auth gap — DONE ✓
- Created `/home/claude/Projects/kyle-projects/argus/argus/ctl/_auth.py`
- Wired `verify_aletheia_key_from_env()` into 4 subcommands (claim/release/rotate/frp)
- Updated `argus/claim/cli.py`: `EXIT_AUTH_DENIED=4` + `AuthKeyError` mapping
- Revert-prove cycle: FIX→PASS, STUB→FINDING, RESTORE→PASS ✓
- Evidence: `REVERT-PROVE.md` written at `tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md`
- tier-c-51: VERDICT=PASS, broken_key_claim_rc=4 ✓

### P2 LC-T22 chaos-ordering — DONE ✓
- MANIFEST.txt re-ordered: daemon-chaos 06/31/32/33/36/37 at positions 49-54 (END)
- LC-T22 doctrine header added to MANIFEST.txt

### P3 F-iter4-1 carryover — DONE ✓
- env.sh already had xxd fix (path-a 2026-05-23)
- Fixed SQL schema bugs in tier-c-14 and tier-c-28 (`status='active'` → `rotated_out_at IS NULL`, `minted_at` → `id`)
- tier-c-14: VERDICT=PASS (rotate_rc=0, token_rotated=YES, old_token_reclaim_rc=1) ✓

### P4 cross-pm-api-probe.py setup fix — DONE ✓
- Added `CREATE TABLE IF NOT EXISTS keys` schema init in `mint_test_scope_key()`
- Added idempotent keyfile overwrite (chmod+unlink before write)
- `cross-pm-api-probe.py setup` exits 0 ✓
- tier-c-41: VERDICT=PASS (cross_rc=4) ✓

---

## Files Modified

**Repo: /home/claude/Projects/kyle-projects/argus/**
- NEW: `argus/ctl/_auth.py`
- MODIFIED: `argus/claim/cli.py`
- MODIFIED: `argus/ctl/claim_session.py`
- MODIFIED: `argus/ctl/release_session.py`
- MODIFIED: `argus/ctl/rotate_break_glass.py`
- MODIFIED: `argus/ctl/force_release_primary.py`
- NEW: `tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md`

**Repo: /home/claude/Projects/argus-v2-livetest/**
- MODIFIED: `scenarios/tier-c/MANIFEST.txt`
- MODIFIED: `scenarios/tier-c/tier-c-14-break-glass-rotation-old-token-rejection-run.sh`
- MODIFIED: `scenarios/tier-c/tier-c-28-concurrency-rotate-break-glass-race-run.sh`
- MODIFIED: `bin/cross-pm-api-probe.py`

---

## Remaining (commit + §13 only)

1. git commit in argus repo (-o flag with explicit paths)
2. git commit in livetest repo (-o flag or add separately)
3. Write `fix-queue-results.md`
4. Send §13 STATUS_REPORT to pm-argus via Hermes
5. Worker exit

---

**Next action:** Stage new files + commit both repos, then §13.
