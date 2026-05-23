# Tier C Iter-5 Fix-Queue Worker — Stage State (Pre-Compact)

**Worker:** tier-c-iter-5-fix-queue-w1
**Parent:** pm-argus
**Date:** 2026-05-23
**Ctx at write:** ~63%
**Status:** FIXES COMPLETE + REVERT-PROVE PASS; pending commit + §13

---

## §0 Identity

Aletheia claimed: 45ad852e, scope: pm-argus, permissions: read-write

---

## §1 Fixes Applied + Verification

### P9 — Regression cluster (02/03/09/10/16) — ROOT CAUSE FIXED

**Fix 3.1 (immediate SQL cleanup, DONE):**
- 99 stale `livetest-*` keys revoked in `~/.aletheia/data/aletheia.db`
- Verified: 0 stale keys remain

**Fix 3.2a (guard investigation):**
- P5 guard in spawn.sh queries MAIN DB (intentional — aletheia Node.js server hardcodes it)
- Guard is CORRECT; no code change needed
- Root issue was teardown not revoking

**Fix 3.2b (coordinator teardown revocation, DONE):**
- File: `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`
- Added `import sqlite3`
- Added `aletheia_key_revoked` to step dict
- Added Step 3b: `UPDATE keys SET revoked=1 WHERE name='livetest-{name}' AND revoked=0` on main DB

**Revert-prove (PASS — LC-T32 COMPLETE):**
- tier-c-02 PASS: `spawn_rc=0 pm_a=2 pm_b=2 tl_a=1 tl_b=1`
- Teardown confirmed: `aletheia_key_revoked: true` for all 4 agents
- Post-teardown stale key count: 0

### P10 — tier-c-32 sidecar-kill

**Investigation result: SELF-FIXED by P9. No separate code change needed.**

Root cause of iter-4 kill_rc=1: P5 collision guard blocked livetest-livetest-sidecar-test-32 key → agent never ran → no hermes-sidecar process → pgrep found nothing → RC=1.

Verified: chaos-inject.sh `pgrep -f "hermes-sidecar.*--agent-id[[:space:]]livetest-sidecar-test-32"` matches `.mcp.json` `"command": "hermes-sidecar"` with `"--agent-id", "livetest-sidecar-test-32"`. After P9 fix, spawn succeeds → sidecar runs → kill works.

### P11 — tier-c-14 break-glass-rotation SKIP→PASS

**Root cause confirmed:**
- tier-c-27 `trap cleanup EXIT` revokes active break_glass_tokens
- tier-c-27 (MANIFEST row 27) runs AFTER tier-c-14 (row 12)
- After iter-N: file has rotated token, DB revoked by tier-c-27's cleanup
- iter-N+1 tier-c-14: env.sh sources file → BGT = old token, TOKEN_COUNT=0 → fresh mint → BGT stale → verify fails → RC=1 → SKIP

**Fix applied, DONE:**
- File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-14-break-glass-rotation-old-token-rejection-run.sh`
- Changed TOKEN_COUNT conditional block to always-fresh approach:
  1. Revoke existing DB tokens via SQL
  2. Mint fresh token
  3. Re-read BGT from file post-mint

---

## §2 Outstanding (NEXT steps post-compact if needed)

1. Write REVERT-PROVE-P9.md in worker dir (in progress)
2. **COMMIT** with `git commit -o <paths>` flag:
   - `argus-v2-livetest/bin/livetest-multi-coordinator.py` (P9)
   - `argus-v2-livetest/scenarios/tier-c/tier-c-14-*-run.sh` (P11)
   - `tier-c-iter-5-fix-queue-w1/REVERT-PROVE-P9.md`
3. Write `tier-c-iter-5-fix-queue-w1/fix-queue-results.md`
4. §13 STATUS_REPORT to pm-argus
5. Worker exits

---

## §3 Post-compact Wake Prompt

> tier-c-iter-5-fix-queue-w1: Read /home/claude/Projects/kyle-projects/argus/comms/2026-05-23-tier-c-iter-5-fix-queue-w1-stage-state.md. Claim Aletheia key: read /home/claude/.aletheia/keys/tier-c-iter-5-fix-queue-w1.key then call mcp__aletheia__claim(key=<content>). Continue at §2: write REVERT-PROVE-P9.md → commit (-o) → fix-queue-results.md → §13 STATUS_REPORT → exit.

---

— tier-c-iter-5-fix-queue-w1, 2026-05-23 ~20:50Z
